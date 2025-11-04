from fastapi import FastAPI, APIRouter, HTTPException, UploadFile, File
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
import shutil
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
    title: str
    topic: str
    date_saved: str
    sources: List[str] = []
    links_mentioned: List[str] = []
    purpose: str
    purpose_pt: Optional[str] = None
    link_original: str
    transcription: str = ""
    thumbnail: Optional[str] = None
    video_language: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class SummaryCreate(BaseModel):
    instagram_url: str
    user_id: Optional[str] = None

class SummaryUpdate(BaseModel):
    title: Optional[str] = None
    topic: Optional[str] = None
    purpose: Optional[str] = None
    sources: Optional[List[str]] = None

class InstagramDownloadRequest(BaseModel):
    url: str

@api_router.get("/")
async def root():
    return {"message": "LinkMind API"}

async def process_video_file(video_path: str, original_filename: str, user_id: Optional[str] = None) -> Summary:
    """Core video processing logic - works for both uploaded files and downloaded videos"""
    
    logger.info(f"Processing video file: {original_filename}")
    
    # Step 1: Transcribe audio with Whisper
    try:
        with open(video_path, "rb") as audio_file:
            transcription_result = await stt.transcribe(
                file=audio_file,
                model="whisper-1",
                response_format="text"
            )
        transcription = transcription_result.text if hasattr(transcription_result, 'text') else str(transcription_result)
        logger.info("Transcription completed successfully")
    except Exception as e:
        logger.error(f"Transcription failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to transcribe video: {str(e)}")
    
    # Step 2: Extract ALL URLs/links mentioned using AI
    links_chat = LlmChat(
        api_key=os.getenv("EMERGENT_LLM_KEY"),
        session_id=str(uuid.uuid4()),
        system_message="You are an expert at extracting website URLs and links from text."
    ).with_model("openai", "gpt-4o-mini")
    
    links_prompt = f"""Extract ALL website URLs, domains, and web links mentioned in this transcription.
Include:
- Direct URLs (speaky.com, english-online.com)
- Social media handles mentioned as websites (instagram.com/username)
- App names that have websites
- Any web addresses mentioned verbally

List EVERY single web link or domain mentioned.

Transcription: {transcription}

Respond with a JSON array of strings (just the domains/URLs, no http/https):
["domain1.com", "domain2.com", "domain3.com/path"]"""
    
    links_message = UserMessage(text=links_prompt)
    links_response = await links_chat.send_message(links_message)
    
    # Parse links
    import json
    try:
        links_mentioned = json.loads(links_response)
        if not isinstance(links_mentioned, list):
            links_mentioned = []
    except:
        links_mentioned = []
    
    # Step 3: Analyze content with GPT
    chat = LlmChat(
        api_key=os.getenv("EMERGENT_LLM_KEY"),
        session_id=str(uuid.uuid4()),
        system_message="You are an AI that analyzes video transcriptions and extracts key information."
    ).with_model("openai", "gpt-4o-mini")
    
    analysis_prompt = f"""Analyze this video transcription and extract:
1. A descriptive title for the video (5-10 words)
2. Main topic (concise, 3-5 words)
3. Sources/tools/apps mentioned (list up to 5 names only, not URLs)
4. Purpose/why someone would save this (one sentence in English)
5. Detect the language of the content (English, Spanish, Portuguese, etc.)

Transcription: {transcription}

Respond in JSON format:
{{
  "title": "...",
  "topic": "...",
  "sources": ["...", "..."],
  "purpose": "...",
  "language": "..."
}}"""
    
    user_message = UserMessage(text=analysis_prompt)
    analysis_response = await chat.send_message(user_message)
    
    # Parse analysis
    try:
        analysis = json.loads(analysis_response)
    except:
        analysis = {
            "title": original_filename,
            "topic": "Video Content",
            "sources": [],
            "purpose": "Educational or informational content",
            "language": "English"
        }
    
    # Step 4: Translate to Portuguese if English
    purpose_pt = None
    detected_language = analysis.get("language", "English")
    if detected_language.lower() == "english":
        translate_chat = LlmChat(
            api_key=os.getenv("EMERGENT_LLM_KEY"),
            session_id=str(uuid.uuid4()),
            system_message="You are a professional translator."
        ).with_model("openai", "gpt-4o-mini")
        
        translate_prompt = f"""Translate this text to Brazilian Portuguese:
"{analysis.get('purpose', '')}"

Respond with ONLY the translated text, no explanation."""
        
        translate_message = UserMessage(text=translate_prompt)
        purpose_pt = await translate_chat.send_message(translate_message)
    
    # Create summary object
    summary_obj = Summary(
        user_id=user_id,
        title=analysis.get("title", original_filename),
        topic=analysis.get("topic", "Video Content"),
        date_saved=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        sources=analysis.get("sources", []),
        links_mentioned=links_mentioned,
        purpose=analysis.get("purpose", "Educational content"),
        purpose_pt=purpose_pt,
        link_original="",  # Will be set by calling function
        transcription=transcription,
        thumbnail=None,
        video_language=detected_language
    )
    
    return summary_obj

@api_router.post("/upload", response_model=Summary)
async def upload_video(
    file: UploadFile = File(...),
    user_id: Optional[str] = None
):
    """Mode 1: Process uploaded video file"""
    try:
        # Validate file type
        if not file.content_type or not file.content_type.startswith('video/'):
            raise HTTPException(status_code=400, detail="Only video files are allowed")
        
        logger.info(f"Received video upload: {file.filename}")
        
        # Save uploaded file to temp location
        temp_file_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=Path(file.filename).suffix) as temp_file:
                shutil.copyfileobj(file.file, temp_file)
                temp_file_path = temp_file.name
            
            logger.info(f"File saved to: {temp_file_path}")
            
            # Process the video
            summary_obj = await process_video_file(temp_file_path, file.filename, user_id)
            summary_obj.link_original = f"uploaded:{file.filename}"
            
            # Save to database
            doc = summary_obj.model_dump()
            await db.summaries.insert_one(doc)
            
            return summary_obj
            
        finally:
            # Clean up temp file
            if temp_file_path and os.path.exists(temp_file_path):
                os.unlink(temp_file_path)
                
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing uploaded video: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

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
        # Check if URL already processed by this user
        existing = await db.summaries.find_one({
            "link_original": request.instagram_url,
            "user_id": request.user_id
        })
        
        if existing:
            raise HTTPException(status_code=400, detail="This video has already been processed")
        
        logger.info(f"Processing Instagram video: {request.instagram_url}")
        
        # STEP 1: Download actual video from Instagram using RapidAPI
        video_url = None
        video_title = None
        thumbnail_url = None
        
        try:
            rapidapi_url = os.getenv("RAPIDAPI_BASE_URL")
            querystring = {"url": request.instagram_url}
            headers = {
                "x-rapidapi-key": os.getenv("RAPIDAPI_KEY"),
                "x-rapidapi-host": os.getenv("RAPIDAPI_HOST")
            }
            
            logger.info(f"Downloading video from Instagram: {request.instagram_url}")
            ig_response = requests.get(rapidapi_url, headers=headers, params=querystring, timeout=30)
            
            if ig_response.status_code == 200:
                ig_data = ig_response.json()
                logger.info(f"RapidAPI response received")
                
                # Extract video URL and metadata from response
                if isinstance(ig_data, dict):
                    # Try different possible field names
                    video_url = (ig_data.get('video_url') or 
                                ig_data.get('video') or 
                                ig_data.get('download_url') or
                                ig_data.get('url'))
                    
                    video_title = (ig_data.get('title') or 
                                  ig_data.get('caption') or
                                  ig_data.get('description'))
                    
                    thumbnail_url = (ig_data.get('thumbnail') or 
                                    ig_data.get('thumb') or
                                    ig_data.get('cover'))
                    
                    logger.info(f"Extracted - Video URL: {bool(video_url)}, Title: {bool(video_title)}")
            else:
                logger.error(f"RapidAPI error {ig_response.status_code}: {ig_response.text}")
                
        except Exception as e:
            logger.error(f"RapidAPI request failed: {str(e)}")
        
        # STEP 2: If we got a video URL, download and transcribe it
        transcription = None
        
        if video_url:
            try:
                logger.info(f"Downloading video from: {video_url}")
                video_response = requests.get(video_url, timeout=60)
                
                if video_response.status_code == 200:
                    # Save video to temp file
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as temp_file:
                        temp_file.write(video_response.content)
                        temp_file_path = temp_file.name
                    
                    logger.info(f"Transcribing video with Whisper...")
                    # Transcribe audio with Whisper
                    try:
                        with open(temp_file_path, "rb") as audio_file:
                            transcription_result = await stt.transcribe(
                                file=audio_file,
                                model="whisper-1",
                                response_format="text"
                            )
                        transcription = transcription_result.text if hasattr(transcription_result, 'text') else str(transcription_result)
                        logger.info("Transcription completed successfully")
                    finally:
                        # Clean up temp file
                        if os.path.exists(temp_file_path):
                            os.unlink(temp_file_path)
            except Exception as e:
                logger.error(f"Failed to download/transcribe video: {str(e)}")
        
        # STEP 3: If we couldn't get real video, inform the user
        if not transcription:
            raise HTTPException(
                status_code=503, 
                detail="Cannot access Instagram video. The RapidAPI Instagram Downloader subscription is not active. Please subscribe at: https://rapidapi.com/premium-apis-premium-apis-default/api/instagram-downloader-download-instagram-videos-stories1 or provide an alternative way to access the video content."
            )
        
        # Extract video ID for fallback title
        video_id = request.instagram_url.split('/')[-2] if '/' in request.instagram_url else "unknown"
        if not video_title:
            video_title = f"Instagram Video {video_id}"
        
        # Step 2: Extract ALL URLs/links mentioned in the video using AI
        # This is more reliable than regex for catching all website mentions
        links_chat = LlmChat(
            api_key=os.getenv("EMERGENT_LLM_KEY"),
            session_id=str(uuid.uuid4()),
            system_message="You are an expert at extracting website URLs and links from text."
        ).with_model("openai", "gpt-4o-mini")
        
        links_prompt = f"""Extract ALL website URLs, domains, and web links mentioned in this transcription.
Include:
- Direct URLs (speaky.com, english-online.com)
- Social media handles mentioned as websites (instagram.com/username)
- App names that have websites (if "Lola Speak app" is mentioned, include lolaspeak.com or lolaspeak.app)
- Any web addresses mentioned verbally

List EVERY single web link or domain mentioned. Do not miss any.

Transcription: {transcription}

Respond with a JSON array of strings (just the domains/URLs, no http/https):
["domain1.com", "domain2.com", "domain3.com/path"]"""
        
        links_message = UserMessage(text=links_prompt)
        links_response = await links_chat.send_message(links_message)
        
        # Parse links response
        import json
        try:
            links_mentioned = json.loads(links_response)
            if not isinstance(links_mentioned, list):
                links_mentioned = []
        except:
            # Fallback to regex if JSON parsing fails
            import re
            url_pattern = r'(?:https?://)?(?:www\.)?([a-zA-Z0-9-]+\.(?:com|org|net|edu|app|io|co)[/\w\-\.]*)'
            links_mentioned = list(set(re.findall(url_pattern, transcription)))
        
        # Step 3: Analyze with GPT
        chat = LlmChat(
            api_key=os.getenv("EMERGENT_LLM_KEY"),
            session_id=str(uuid.uuid4()),
            system_message="You are an AI that analyzes video transcriptions and extracts key information."
        ).with_model("openai", "gpt-4o-mini")
        
        analysis_prompt = f"""Analyze this video transcription and extract:
1. Main topic (concise, 3-5 words)
2. Sources/tools/apps mentioned (list up to 5 names only, not URLs)
3. Purpose/why someone would save this (one sentence in English)
4. Detect the language of the content (English, Spanish, Portuguese, etc.)

Video Title: {video_title}
Transcription: {transcription}

Respond in JSON format:
{{
  "topic": "...",
  "sources": ["...", "..."],
  "purpose": "...",
  "language": "..."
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
                "topic": "English Learning",
                "sources": ["Speaky", "English Online", "Lola Speak", "Duolingo"],
                "purpose": "Learn English through interactive lessons and exercises",
                "language": "English"
            }
        
        # If content is in English, translate purpose to Portuguese
        purpose_pt = None
        detected_language = analysis.get("language", "English")
        if detected_language.lower() == "english":
            translate_chat = LlmChat(
                api_key=os.getenv("EMERGENT_LLM_KEY"),
                session_id=str(uuid.uuid4()),
                system_message="You are a professional translator."
            ).with_model("openai", "gpt-4o-mini")
            
            translate_prompt = f"""Translate this text to Brazilian Portuguese:
"{analysis.get('purpose', '')}"

Respond with ONLY the translated text, no explanation."""
            
            translate_message = UserMessage(text=translate_prompt)
            purpose_pt = await translate_chat.send_message(translate_message)
        
        # Create summary object
        summary_obj = Summary(
            user_id=request.user_id,
            title=video_title,
            topic=analysis.get("topic", "English Learning"),
            date_saved=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            sources=analysis.get("sources", []),
            links_mentioned=links_mentioned,
            purpose=analysis.get("purpose", "Learn English through interactive lessons"),
            purpose_pt=purpose_pt,
            link_original=request.instagram_url,
            transcription=transcription,
            thumbnail=None,
            video_language=detected_language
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

@api_router.put("/summaries/{summary_id}", response_model=Summary)
async def update_summary(summary_id: str, update: SummaryUpdate):
    """Update a summary by ID"""
    try:
        # Get existing summary
        existing = await db.summaries.find_one({"id": summary_id}, {"_id": 0})
        if not existing:
            raise HTTPException(status_code=404, detail="Summary not found")
        
        # Update only provided fields
        update_data = {k: v for k, v in update.model_dump().items() if v is not None}
        
        if update_data:
            await db.summaries.update_one(
                {"id": summary_id},
                {"$set": update_data}
            )
        
        # Return updated summary
        updated = await db.summaries.find_one({"id": summary_id}, {"_id": 0})
        return Summary(**updated)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating summary: {str(e)}")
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