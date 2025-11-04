import { useState, useEffect, useRef } from 'react';
import { Brain, LogOut, Link2, Loader2, Trash2, Edit2, Save, X, Upload, FileVideo } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardContent } from '@/components/ui/card';
import { Textarea } from '@/components/ui/textarea';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { api } from '../App';
import { toast } from 'sonner';

const Dashboard = ({ user, isGuest, onLogout }) => {
  const [url, setUrl] = useState('');
  const [loading, setLoading] = useState(false);
  const [summaries, setSummaries] = useState([]);
  const [fetchingData, setFetchingData] = useState(true);
  const [editingId, setEditingId] = useState(null);
  const [editForm, setEditForm] = useState({});
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [processingMode, setProcessingMode] = useState('upload');
  const fileInputRef = useRef(null);

  useEffect(() => {
    loadSummaries();
  }, [user, isGuest]);

  const loadSummaries = async () => {
    try {
      setFetchingData(true);
      if (isGuest) {
        // Load from local storage
        const stored = localStorage.getItem('linkmind_summaries');
        if (stored) {
          setSummaries(JSON.parse(stored));
        }
      } else if (user) {
        // Load from API
        const response = await api.get(`/summaries?user_id=${user.uid}`);
        setSummaries(response.data);
      }
    } catch (error) {
      console.error('Error loading summaries:', error);
      toast.error('Failed to load summaries');
    } finally {
      setFetchingData(false);
    }
  };

  const handleFileSelect = (e) => {
    const file = e.target.files?.[0];
    if (file) {
      // Validate file type
      if (!file.type.startsWith('video/')) {
        toast.error('Please select a video file');
        return;
      }
      setSelectedFile(file);
      toast.success(`Selected: ${file.name}`);
    }
  };

  const handleFileDrop = (e) => {
    e.preventDefault();
    const file = e.dataTransfer.files?.[0];
    if (file) {
      if (!file.type.startsWith('video/')) {
        toast.error('Please drop a video file');
        return;
      }
      setSelectedFile(file);
      toast.success(`Selected: ${file.name}`);
    }
  };

  const handleDragOver = (e) => {
    e.preventDefault();
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      toast.error('Please select a video file');
      return;
    }

    setLoading(true);
    setUploadProgress(10);

    try {
      const formData = new FormData();
      formData.append('file', selectedFile);
      if (user?.uid) {
        formData.append('user_id', user.uid);
      }

      setUploadProgress(30);
      toast.info('Uploading video...');

      const response = await api.post('/upload', formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
        onUploadProgress: (progressEvent) => {
          const progress = Math.round(
            (progressEvent.loaded * 70) / progressEvent.total + 30
          );
          setUploadProgress(progress);
        },
      });

      setUploadProgress(100);
      const newSummary = response.data;

      if (isGuest) {
        const updated = [newSummary, ...summaries];
        localStorage.setItem('linkmind_summaries', JSON.stringify(updated));
        setSummaries(updated);
      } else {
        await loadSummaries();
      }

      setSelectedFile(null);
      setUploadProgress(0);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      toast.success('Video processed successfully!');
    } catch (error) {
      console.error('Error uploading video:', error);
      toast.error(error.response?.data?.detail || 'Failed to process video');
      setUploadProgress(0);
    } finally {
      setLoading(false);
    }
  };

  const handleProcess = async () => {
    if (!url.trim()) {
      toast.error('Please enter a video URL');
      return;
    }

    setLoading(true);
    try {
      const response = await api.post('/process', {
        instagram_url: url,
        user_id: user?.uid || null,
      });

      const newSummary = response.data;

      if (isGuest) {
        const updated = [newSummary, ...summaries];
        localStorage.setItem('linkmind_summaries', JSON.stringify(updated));
        setSummaries(updated);
      } else {
        await loadSummaries();
      }

      setUrl('');
      toast.success('Video processed successfully!');
    } catch (error) {
      console.error('Error processing video:', error);
      const errorMsg = error.response?.data?.detail || 'Failed to process video';
      
      // If URL streaming fails, suggest upload mode
      if (errorMsg.includes('cannot be read directly')) {
        toast.error(errorMsg + ' Try uploading the file instead.', {
          duration: 5000,
        });
        setProcessingMode('upload');
      } else {
        toast.error(errorMsg);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (summaryId) => {
    try {
      if (isGuest) {
        const updated = summaries.filter((s) => s.id !== summaryId);
        localStorage.setItem('linkmind_summaries', JSON.stringify(updated));
        setSummaries(updated);
      } else {
        await api.delete(`/summaries/${summaryId}`);
        await loadSummaries();
      }
      toast.success('Summary deleted');
    } catch (error) {
      console.error('Error deleting summary:', error);
      toast.error('Failed to delete summary');
    }
  };

  const startEdit = (summary) => {
    setEditingId(summary.id);
    setEditForm({
      title: summary.title,
      topic: summary.topic,
      purpose: summary.purpose,
      sources: summary.sources.join(', '),
    });
  };

  const cancelEdit = () => {
    setEditingId(null);
    setEditForm({});
  };

  const saveEdit = async (summaryId) => {
    try {
      const updateData = {
        title: editForm.title,
        topic: editForm.topic,
        purpose: editForm.purpose,
        sources: editForm.sources.split(',').map((s) => s.trim()).filter(Boolean),
      };

      if (isGuest) {
        const updated = summaries.map((s) =>
          s.id === summaryId ? { ...s, ...updateData } : s
        );
        localStorage.setItem('linkmind_summaries', JSON.stringify(updated));
        setSummaries(updated);
      } else {
        await api.put(`/summaries/${summaryId}`, updateData);
        await loadSummaries();
      }

      toast.success('Summary updated');
      setEditingId(null);
      setEditForm({});
    } catch (error) {
      console.error('Error updating summary:', error);
      toast.error('Failed to update summary');
    }
  };

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-white border-b border-gray-200">
        <div className="container mx-auto px-4 py-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="p-2 bg-gray-900 rounded-lg">
              <Brain className="w-5 h-5 text-white" />
            </div>
            <span
              className="text-xl font-bold text-gray-900"
              style={{ fontFamily: 'Manrope, sans-serif' }}
            >
              LinkMind
            </span>
          </div>
          <div className="flex items-center gap-4">
            {user && (
              <div className="flex items-center gap-2">
                <img
                  src={user.photoURL}
                  alt={user.displayName}
                  className="w-8 h-8 rounded-full"
                />
                <span className="text-sm text-gray-700 hidden sm:block">
                  {user.displayName}
                </span>
              </div>
            )}
            {isGuest && (
              <span className="text-sm text-gray-600 bg-gray-100 px-3 py-1 rounded-full">
                Guest Mode
              </span>
            )}
            <Button
              data-testid="logout-btn"
              onClick={onLogout}
              variant="ghost"
              size="sm"
              className="gap-2"
            >
              <LogOut className="w-4 h-4" />
              <span className="hidden sm:inline">Logout</span>
            </Button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="container mx-auto px-4 py-8 max-w-4xl">
        {/* Input Section with Tabs */}
        <div className="mb-8">
          <Card className="border-gray-200 shadow-sm">
            <CardContent className="p-6">
              <Tabs value={processingMode} onValueChange={setProcessingMode}>
                <TabsList className="grid w-full grid-cols-2 mb-4">
                  <TabsTrigger value="upload" data-testid="upload-tab">
                    <Upload className="w-4 h-4 mr-2" />
                    Upload File
                  </TabsTrigger>
                  <TabsTrigger value="url" data-testid="url-tab">
                    <Link2 className="w-4 h-4 mr-2" />
                    From URL
                  </TabsTrigger>
                </TabsList>

                <TabsContent value="upload" className="space-y-4">
                  <div
                    className="border-2 border-dashed border-gray-300 rounded-xl p-8 text-center cursor-pointer hover:border-gray-400 transition-colors"
                    onDrop={handleFileDrop}
                    onDragOver={handleDragOver}
                    onClick={() => fileInputRef.current?.click()}
                  >
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept="video/*"
                      onChange={handleFileSelect}
                      className="hidden"
                    />
                    <FileVideo className="w-12 h-12 mx-auto mb-4 text-gray-400" />
                    {selectedFile ? (
                      <div>
                        <p className="text-sm font-medium text-gray-900">
                          {selectedFile.name}
                        </p>
                        <p className="text-xs text-gray-500 mt-1">
                          {(selectedFile.size / 1024 / 1024).toFixed(2)} MB
                        </p>
                      </div>
                    ) : (
                      <div>
                        <p className="text-sm text-gray-600">
                          Drop your video here or click to browse
                        </p>
                        <p className="text-xs text-gray-400 mt-1">
                          Supports MP4, MOV, AVI and other video formats
                        </p>
                      </div>
                    )}
                  </div>

                  {uploadProgress > 0 && (
                    <div className="space-y-2">
                      <div className="flex justify-between text-sm text-gray-600">
                        <span>Processing...</span>
                        <span>{uploadProgress}%</span>
                      </div>
                      <div className="w-full bg-gray-200 rounded-full h-2">
                        <div
                          className="bg-gray-900 h-2 rounded-full transition-all"
                          style={{ width: `${uploadProgress}%` }}
                        />
                      </div>
                    </div>
                  )}

                  <Button
                    onClick={handleUpload}
                    disabled={loading || !selectedFile}
                    className="w-full bg-gray-900 hover:bg-gray-800 text-white py-6 rounded-xl font-medium"
                  >
                    {loading ? (
                      <>
                        <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                        Processing Video...
                      </>
                    ) : (
                      <>
                        <Upload className="w-4 h-4 mr-2" />
                        Process Video
                      </>
                    )}
                  </Button>
                </TabsContent>

                <TabsContent value="url" className="space-y-4">
                  <div className="text-sm text-gray-600 bg-gray-50 p-3 rounded-lg mb-4">
                    ℹ️ Note: URL processing may not work for all videos due to platform restrictions. 
                    If it fails, please use the Upload File option.
                  </div>
                  <div className="flex gap-3">
                    <div className="flex-1 relative">
                      <Link2 className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
                      <Input
                        data-testid="url-input"
                        type="text"
                        placeholder="Paste video URL (Instagram, YouTube, etc.)"
                        value={url}
                        onChange={(e) => setUrl(e.target.value)}
                        onKeyDown={(e) => e.key === 'Enter' && handleProcess()}
                        disabled={loading}
                        className="pl-10 py-6 rounded-xl border-gray-300 focus:ring-gray-900 focus:border-gray-900"
                      />
                    </div>
                    <Button
                      data-testid="process-btn"
                      onClick={handleProcess}
                      disabled={loading || !url.trim()}
                      className="bg-gray-900 hover:bg-gray-800 text-white px-8 py-6 rounded-xl font-medium"
                    >
                      {loading ? (
                        <>
                          <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                          Processing...
                        </>
                      ) : (
                        'Process'
                      )}
                    </Button>
                  </div>
                </TabsContent>
              </Tabs>
            </CardContent>
          </Card>
        </div>

        {/* Summaries Section */}
        <div>
          <h2 className="text-2xl font-bold text-gray-900 mb-4">
            Your Summaries
          </h2>

          {fetchingData ? (
            <div className="text-center py-12 text-gray-500">
              <Loader2 className="w-8 h-8 animate-spin mx-auto mb-2" />
              Loading summaries...
            </div>
          ) : summaries.length === 0 ? (
            <div className="text-center py-12 text-gray-500">
              <Brain className="w-12 h-12 mx-auto mb-4 text-gray-300" />
              <p>No summaries yet. Process your first video above!</p>
            </div>
          ) : (
            <div className="space-y-4" data-testid="summaries-list">
              {summaries.map((summary) => (
                <Card
                  key={summary.id}
                  className="border-gray-200 hover:shadow-md transition-shadow"
                  data-testid={`summary-card-${summary.id}`}
                >
                  <CardContent className="p-6">
                    <div className="flex gap-4">
                      {summary.thumbnail && (
                        <img
                          src={summary.thumbnail}
                          alt={summary.title || summary.topic}
                          className="w-24 h-24 rounded-lg object-cover flex-shrink-0"
                        />
                      )}
                      <div className="flex-1 min-w-0">
                        {editingId === summary.id ? (
                          <div className="space-y-3">
                            <div>
                              <label className="text-xs text-gray-600 mb-1 block">
                                Title
                              </label>
                              <Input
                                value={editForm.title}
                                onChange={(e) =>
                                  setEditForm({ ...editForm, title: e.target.value })
                                }
                                className="text-lg font-semibold"
                              />
                            </div>
                            <div>
                              <label className="text-xs text-gray-600 mb-1 block">
                                Topic
                              </label>
                              <Input
                                value={editForm.topic}
                                onChange={(e) =>
                                  setEditForm({ ...editForm, topic: e.target.value })
                                }
                              />
                            </div>
                            <div>
                              <label className="text-xs text-gray-600 mb-1 block">
                                Purpose
                              </label>
                              <Textarea
                                value={editForm.purpose}
                                onChange={(e) =>
                                  setEditForm({ ...editForm, purpose: e.target.value })
                                }
                                rows={2}
                              />
                            </div>
                            <div>
                              <label className="text-xs text-gray-600 mb-1 block">
                                Sources (comma separated)
                              </label>
                              <Input
                                value={editForm.sources}
                                onChange={(e) =>
                                  setEditForm({ ...editForm, sources: e.target.value })
                                }
                              />
                            </div>
                            <div className="flex gap-2">
                              <Button
                                onClick={() => saveEdit(summary.id)}
                                size="sm"
                                className="bg-gray-900 hover:bg-gray-800"
                              >
                                <Save className="w-4 h-4 mr-1" />
                                Save
                              </Button>
                              <Button
                                onClick={cancelEdit}
                                size="sm"
                                variant="outline"
                              >
                                <X className="w-4 h-4 mr-1" />
                                Cancel
                              </Button>
                            </div>
                          </div>
                        ) : (
                          <>
                            <div className="flex items-start justify-between gap-2 mb-2">
                              <div className="flex-1">
                                <h3 className="text-lg font-semibold text-gray-900 mb-1">
                                  {summary.title || summary.topic}
                                </h3>
                                {summary.title && (
                                  <p className="text-sm text-gray-500">
                                    {summary.topic}
                                  </p>
                                )}
                              </div>
                              <div className="flex gap-1">
                                <Button
                                  data-testid={`edit-btn-${summary.id}`}
                                  onClick={() => startEdit(summary)}
                                  variant="ghost"
                                  size="sm"
                                  className="text-gray-600 hover:text-gray-900 hover:bg-gray-100"
                                >
                                  <Edit2 className="w-4 h-4" />
                                </Button>
                                <Button
                                  data-testid={`delete-btn-${summary.id}`}
                                  onClick={() => handleDelete(summary.id)}
                                  variant="ghost"
                                  size="sm"
                                  className="text-red-600 hover:text-red-700 hover:bg-red-50"
                                >
                                  <Trash2 className="w-4 h-4" />
                                </Button>
                              </div>
                            </div>
                            <p className="text-sm text-gray-600 mb-2">
                              {summary.purpose}
                            </p>
                            {summary.purpose_pt && (
                              <p className="text-sm text-gray-500 italic mb-3">
                                🇧🇷 {summary.purpose_pt}
                              </p>
                            )}
                            <div className="flex flex-wrap gap-2 mb-3">
                              {summary.sources.map((source, idx) => (
                                <span
                                  key={idx}
                                  className="text-xs bg-gray-100 text-gray-700 px-2 py-1 rounded-full"
                                >
                                  {source}
                                </span>
                              ))}
                            </div>
                            {summary.links_mentioned && summary.links_mentioned.length > 0 && (
                              <div className="mb-3">
                                <p className="text-xs text-gray-500 font-medium mb-1">
                                  🔗 Links mentioned:
                                </p>
                                <div className="flex flex-wrap gap-2">
                                  {summary.links_mentioned.map((link, idx) => (
                                    <a
                                      key={idx}
                                      href={`https://${link}`}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="text-xs text-blue-600 hover:underline"
                                    >
                                      {link}
                                    </a>
                                  ))}
                                </div>
                              </div>
                            )}
                            <div className="flex items-center gap-4 text-xs text-gray-500">
                              <span>Saved: {summary.date_saved}</span>
                              <a
                                href={summary.link_original}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="text-gray-900 hover:underline flex items-center gap-1"
                              >
                                <Link2 className="w-3 h-3" />
                                View Original
                              </a>
                            </div>
                            {summary.transcription && (
                              <details className="mt-3">
                                <summary className="text-sm text-gray-700 cursor-pointer hover:text-gray-900">
                                  View Transcription
                                </summary>
                                <p className="text-sm text-gray-600 mt-2 pl-4 border-l-2 border-gray-200">
                                  {summary.transcription}
                                </p>
                              </details>
                            )}
                          </>
                        )}
                      </div>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      </main>
    </div>
  );
};

export default Dashboard;