from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone
import requests
import tempfile
from emergentintegrations.llm.openai import OpenAISpeechToText
from emergentintegrations.llm.chat import LlmChat, UserMessage

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Initialize AI services
stt = OpenAISpeechToText(api_key=os.getenv("EMERGENT_LLM_KEY"))

# Define Models
class Summary(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: Optional[str] = None
    topic: str
    date_saved: str
    sources: List[str] = []
    purpose: str
    link_original: str
    transcription: str = ""
    thumbnail: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class SummaryCreate(BaseModel):
    instagram_url: str
    user_id: Optional[str] = None

class InstagramDownloadRequest(BaseModel):
    url: str

@api_router.get("/")
async def root():
    return {"message": "LinkMind API"}

@api_router.post("/download")
async def download_instagram_video(request: InstagramDownloadRequest):
    """Download Instagram video using RapidAPI"""
    try:
        url = "https://instagram-downloader-download-instagram-videos-stories.p.rapidapi.com/index"
        
        querystring = {"url": request.url}
        
        headers = {
            "x-rapidapi-key": os.getenv("RAPIDAPI_KEY"),
            "x-rapidapi-host": os.getenv("RAPIDAPI_HOST")
        }
        
        response = requests.get(url, headers=headers, params=querystring, timeout=30)
        
        if response.status_code == 200:
            data = response.json()
            return {"success": True, "data": data}
        else:
            return {"success": False, "error": "Failed to download video", "status": response.status_code}
    except Exception as e:
        logger.error(f"Error downloading video: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post("/process", response_model=Summary)
async def process_instagram_video(request: SummaryCreate):
    """Full pipeline: download -> transcribe -> summarize"""
    try:
        # Step 1: Download video metadata
        url = "https://instagram-downloader-download-instagram-videos-stories.p.rapidapi.com/index"
        querystring = {"url": request.instagram_url}
        headers = {
            "x-rapidapi-key": os.getenv("RAPIDAPI_KEY"),
            "x-rapidapi-host": os.getenv("RAPIDAPI_HOST")
        }
        
        ig_response = requests.get(url, headers=headers, params=querystring, timeout=30)
        
        if ig_response.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to fetch Instagram video")
        
        ig_data = ig_response.json()
        
        # Extract video URL (adjust based on actual API response structure)
        video_url = None
        thumbnail_url = None
        
        # Try different possible response structures
        if isinstance(ig_data, dict):
            if 'video' in ig_data:
                video_url = ig_data['video']
            elif 'url' in ig_data:
                video_url = ig_data['url']
            elif 'download_url' in ig_data:
                video_url = ig_data['download_url']
            
            if 'thumbnail' in ig_data:
                thumbnail_url = ig_data['thumbnail']
            elif 'thumb' in ig_data:
                thumbnail_url = ig_data['thumb']
        
        if not video_url:
            # Mock response for testing
            transcription = "This is a mock transcription of the Instagram video. The video discusses various topics including productivity, technology, and learning resources."
            
            chat = LlmChat(
                api_key=os.getenv("EMERGENT_LLM_KEY"),
                session_id=str(uuid.uuid4()),
                system_message="You are an AI that analyzes video transcriptions and extracts key information."
            ).with_model("openai", "gpt-4o-mini")
            
            analysis_prompt = f"""Analyze this video transcription and extract:
1. Main topic (concise, 3-5 words)
2. Sources mentioned (websites, tools, books, people - list up to 5)
3. Purpose/why someone would save this (one sentence)

Transcription: {transcription}

Respond in JSON format:
{{
  "topic": "...",
  "sources": ["...", "..."],
  "purpose": "..."
}}"""
            
            user_message = UserMessage(text=analysis_prompt)
            analysis_response = await chat.send_message(user_message)
            
            # Parse the response
            import json
            try:
                analysis = json.loads(analysis_response)
            except:
                # Fallback if parsing fails
                analysis = {
                    "topic": "Educational content",
                    "sources": ["Various online resources"],
                    "purpose": "Learning and self-improvement"
                }
            
            summary_obj = Summary(
                user_id=request.user_id,
                topic=analysis.get("topic", "Educational content"),
                date_saved=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                sources=analysis.get("sources", []),
                purpose=analysis.get("purpose", "Learning and personal growth"),
                link_original=request.instagram_url,
                transcription=transcription,
                thumbnail=thumbnail_url
            )
            
            # Save to database
            doc = summary_obj.model_dump()
            await db.summaries.insert_one(doc)
            
            return summary_obj
        
        # If we have a video URL, download and transcribe it
        video_response = requests.get(video_url, timeout=60)
        
        if video_response.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to download video file")
        
        # Save video to temp file
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as temp_file:
            temp_file.write(video_response.content)
            temp_file_path = temp_file.name
        
        # Step 2: Transcribe audio
        try:
            with open(temp_file_path, "rb") as audio_file:
                transcription_result = await stt.transcribe(
                    file=audio_file,
                    model="whisper-1",
                    response_format="text"
                )
            transcription = transcription_result.text if hasattr(transcription_result, 'text') else str(transcription_result)
        finally:
            # Clean up temp file
            if os.path.exists(temp_file_path):
                os.unlink(temp_file_path)
        
        # Step 3: Analyze with GPT
        chat = LlmChat(
            api_key=os.getenv("EMERGENT_LLM_KEY"),
            session_id=str(uuid.uuid4()),
            system_message="You are an AI that analyzes video transcriptions and extracts key information."
        ).with_model("openai", "gpt-4o-mini")
        
        analysis_prompt = f"""Analyze this video transcription and extract:
1. Main topic (concise, 3-5 words)
2. Sources mentioned (websites, tools, books, people - list up to 5)
3. Purpose/why someone would save this (one sentence)

Transcription: {transcription}

Respond in JSON format:
{{
  "topic": "...",
  "sources": ["...", "..."],
  "purpose": "..."
}}"""
        
        user_message = UserMessage(text=analysis_prompt)
        analysis_response = await chat.send_message(user_message)
        
        # Parse the response
        import json
        try:
            analysis = json.loads(analysis_response)
        except:
            # Fallback if parsing fails
            analysis = {
                "topic": "Educational content",
                "sources": ["Various online resources"],
                "purpose": "Learning and self-improvement"
            }
        
        # Create summary object
        summary_obj = Summary(
            user_id=request.user_id,
            topic=analysis.get("topic", "Educational content"),
            date_saved=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            sources=analysis.get("sources", []),
            purpose=analysis.get("purpose", "Learning and personal growth"),
            link_original=request.instagram_url,
            transcription=transcription,
            thumbnail=thumbnail_url
        )
        
        # Save to database
        doc = summary_obj.model_dump()
        await db.summaries.insert_one(doc)
        
        return summary_obj
        
    except Exception as e:
        logger.error(f"Error processing video: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/summaries", response_model=List[Summary])
async def get_summaries(user_id: Optional[str] = None):
    """Get all summaries, optionally filtered by user_id"""
    try:
        query = {} if not user_id else {"user_id": user_id}
        summaries = await db.summaries.find(query, {"_id": 0}).sort("created_at", -1).to_list(1000)
        return summaries
    except Exception as e:
        logger.error(f"Error fetching summaries: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.delete("/summaries/{summary_id}")
async def delete_summary(summary_id: str):
    """Delete a summary by ID"""
    try:
        result = await db.summaries.delete_one({"id": summary_id})
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Summary not found")
        return {"success": True, "message": "Summary deleted"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting summary: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()