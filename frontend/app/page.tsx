"use client";

import { useEffect, useState, useCallback, useRef } from "react";
import { 
  Upload, MessageSquare, BookOpen, RefreshCw, 
  CheckCircle2, XCircle, AlertCircle, FileText, 
  Clock, Check, Loader2, Send, HelpCircle, ShieldAlert,
  Trash2, Trash, Database, Menu, X, Info
} from "lucide-react";

interface DocumentMeta {
  document_id: string;
  filename: string;
  file_type: string;
  file_size: number;
  upload_timestamp: string;
  status: "uploaded" | "processing" | "processed" | "failed";
  number_of_chunks: number;
  error_message?: string;
}

interface SourceMeta {
  filename: string;
  document_id: string;
  chunk_id: string;
  page_number: number | null;
  relevance_score: number | null;
}

interface Message {
  id: string;
  sender: "user" | "assistant";
  text: string;
  sources?: SourceMeta[];
  timestamp: Date;
}

export default function Home() {
  const [backendStatus, setBackendStatus] = useState<"checking" | "connected" | "unavailable">("checking");
  
  // Document library states
  const [documents, setDocuments] = useState<DocumentMeta[]>([]);
  const [loadingDocs, setLoadingDocs] = useState<boolean>(true);
  const [uploading, setUploading] = useState<boolean>(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState<boolean>(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  
  // RAG Chat states
  const [messages, setMessages] = useState<Message[]>([
    {
      id: "welcome",
      sender: "assistant",
      text: "Hello! I am your AI Knowledge Assistant. Upload company files (PDF, DOCX, TXT), and I can answer your questions based only on your document base. Ask me anything!",
      timestamp: new Date()
    }
  ]);
  const [inputText, setInputText] = useState<string>("");
  const [queryLoading, setQueryLoading] = useState<boolean>(false);
  const [queryError, setQueryError] = useState<string | null>(null);
  
  const fileInputRef = useRef<HTMLInputElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const backendUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

  // Check Backend Connection Status
  const checkHealth = useCallback(async () => {
    setBackendStatus("checking");
    try {
      const response = await fetch(`${backendUrl}/health`, { method: "GET" });
      if (response.ok) {
        const data = await response.json();
        if (data.status === "ok") {
          setBackendStatus("connected");
        } else {
          setBackendStatus("unavailable");
        }
      } else {
        setBackendStatus("unavailable");
      }
    } catch {
      setBackendStatus("unavailable");
    }
  }, [backendUrl]);

  // Fetch Documents List
  const fetchDocuments = useCallback(async () => {
    try {
      const response = await fetch(`${backendUrl}/api/v1/documents`);
      if (response.ok) {
        const data = await response.json();
        setDocuments(data);
      }
    } catch (err) {
      console.error("Failed to fetch documents", err);
    } finally {
      setLoadingDocs(false);
    }
  }, [backendUrl]);

  // Handle document upload
  const uploadFile = async (file: File) => {
    setUploading(true);
    setUploadError(null);
    setUploadSuccess(null);

    const ext = file.name.split(".").pop()?.toLowerCase();
    if (!ext || !["pdf", "docx", "txt"].includes(ext)) {
      setUploadError("Unsupported file type. Only PDF, DOCX, and TXT files are allowed.");
      setUploading(false);
      return;
    }

    const MAX_SIZE = 10 * 1024 * 1024;
    if (file.size > MAX_SIZE) {
      setUploadError("File size exceeds 10MB limit.");
      setUploading(false);
      return;
    }

    if (file.size === 0) {
      setUploadError("Empty files cannot be uploaded.");
      setUploading(false);
      return;
    }

    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await fetch(`${backendUrl}/api/v1/documents/upload`, {
        method: "POST",
        body: formData,
      });

      if (response.status === 201) {
        const result = await response.json();
        setUploadSuccess(`Successfully uploaded ${result.filename}!`);
        fetchDocuments();
      } else {
        const errData = await response.json();
        const msg = errData.error?.message || errData.detail || "Upload failed. Please check file formatting.";
        setUploadError(msg);
      }
    } catch (err) {
      setUploadError("Could not connect to upload service. Ensure backend is running.");
    } finally {
      setUploading(false);
    }
  };

  // Handle document delete
  const handleDeleteDocument = async (documentId: string, filename: string) => {
    if (!confirm(`Are you sure you want to delete ${filename}? This will remove all chunks and vectors.`)) {
      return;
    }
    
    setDeletingId(documentId);
    setUploadError(null);
    setUploadSuccess(null);

    try {
      const response = await fetch(`${backendUrl}/api/v1/documents/${documentId}`, {
        method: "DELETE"
      });

      if (response.ok) {
        setUploadSuccess(`Successfully deleted ${filename}`);
        fetchDocuments();
        // Clear references from messages if any
        setMessages(prev => prev.map(msg => {
          if (msg.sources) {
            return {
              ...msg,
              sources: msg.sources.filter(s => s.document_id !== documentId)
            };
          }
          return msg;
        }));
      } else {
        const errData = await response.json();
        const msg = errData.error?.message || errData.detail || "Deletion failed.";
        setUploadError(msg);
      }
    } catch (err) {
      setUploadError("Could not connect to service to delete document.");
    } finally {
      setDeletingId(null);
    }
  };

  // Drag and drop handlers
  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      uploadFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      uploadFile(e.target.files[0]);
    }
  };

  const triggerFileInput = () => {
    fileInputRef.current?.click();
  };

  // Chat Query handler
  const handleSendQuery = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const queryText = inputText.trim();
    if (!queryText || queryLoading) return;

    // 1. Add user message
    const userMessageId = Math.random().toString(36).substring(2, 9);
    const userMessage: Message = {
      id: userMessageId,
      sender: "user",
      text: queryText,
      timestamp: new Date()
    };
    
    setMessages(prev => [...prev, userMessage]);
    setInputText("");
    setQueryLoading(true);
    setQueryError(null);

    try {
      const response = await fetch(`${backendUrl}/api/v1/chat/query`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ question: queryText }),
      });

      if (response.ok) {
        const data = await response.json();
        const assistantMessage: Message = {
          id: Math.random().toString(36).substring(2, 9),
          sender: "assistant",
          text: data.answer,
          sources: data.sources,
          timestamp: new Date()
        };
        setMessages(prev => [...prev, assistantMessage]);
      } else {
        const errData = await response.json();
        const msg = errData.error?.message || errData.detail || "Failed to fetch response.";
        setQueryError(msg);
      }
    } catch (err) {
      setQueryError("Could not connect to query service. Ensure backend is running.");
    } finally {
      setQueryLoading(false);
    }
  };

  // Scroll to bottom of chat
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, queryLoading]);

  // Initial loads
  useEffect(() => {
    checkHealth();
    fetchDocuments();
  }, [checkHealth, fetchDocuments]);

  // Polling effect: Refresh list while files are in processing status
  useEffect(() => {
    const hasProcessingDocs = documents.some(
      (doc) => doc.status === "processing" || doc.status === "uploaded"
    );

    if (hasProcessingDocs) {
      const interval = setInterval(() => {
        fetchDocuments();
      }, 2500);
      return () => clearInterval(interval);
    }
  }, [documents, fetchDocuments]);

  // Bytes formatter
  const formatBytes = (bytes: number) => {
    if (bytes === 0) return "0 Bytes";
    const k = 1024;
    const sizes = ["Bytes", "KB", "MB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + " " + sizes[i];
  };

  // Format timestamp nicely
  const formatTimestamp = (isoStr: string) => {
    try {
      const date = new Date(isoStr);
      return date.toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit"
      });
    } catch {
      return isoStr;
    }
  };

  // Get source mapping for the latest assistant message to render in the right panel
  const latestAssistantMessage = [...messages]
    .reverse()
    .find(m => m.sender === "assistant" && m.id !== "welcome");

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 flex flex-col font-sans">
      {/* Header Banner */}
      <header className="bg-white border-b border-slate-200 px-6 py-4 shadow-sm z-10 sticky top-0">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row justify-between items-center gap-4">
          <div className="flex items-center gap-3">
            <div className="bg-blue-600 text-white p-2.5 rounded-xl flex items-center justify-center shadow-md shadow-blue-500/25">
              <Database size={20} className="stroke-[2.5]" />
            </div>
            <div>
              <h1 className="text-lg font-extrabold text-slate-900 tracking-tight flex items-center gap-2">
                Knowledge Assistant
                <span className="text-[10px] tracking-widest uppercase px-2 py-0.5 rounded-full font-bold bg-blue-50 text-blue-700 border border-blue-100">
                  RAG
                </span>
              </h1>
              <p className="text-xs text-slate-500 font-medium">Internship Project • Sourced Local Knowledge base</p>
            </div>
          </div>

          {/* Connection Status Indicator */}
          <div className="flex items-center gap-3 bg-slate-100 px-4 py-2 rounded-full text-xs font-semibold shadow-inner">
            <span className="text-slate-500">Service:</span>
            {backendStatus === "checking" && (
              <span className="flex items-center gap-1.5 text-amber-600 animate-pulse">
                <RefreshCw size={14} className="animate-spin" />
                Connecting...
              </span>
            )}
            {backendStatus === "connected" && (
              <span className="flex items-center gap-1.5 text-emerald-600">
                <CheckCircle2 size={14} className="fill-emerald-50" />
                Backend Connected
              </span>
            )}
            {backendStatus === "unavailable" && (
              <span className="flex items-center gap-1.5 text-rose-600">
                <XCircle size={14} className="fill-rose-50" />
                Offline
              </span>
            )}
            <button
              onClick={checkHealth}
              className="p-1 hover:bg-slate-200 rounded-full transition-colors ml-1"
              title="Refresh Connection"
            >
              <RefreshCw size={12} className={backendStatus === "checking" ? "animate-spin" : ""} />
            </button>
          </div>
        </div>
      </header>

      {/* Main Layout Grid */}
      <main className="flex-1 max-w-7xl mx-auto w-full p-4 md:p-6 grid grid-cols-1 lg:grid-cols-3 gap-6">
        
        {/* Left Column: File Loader & List */}
        <section className="lg:col-span-1 flex flex-col gap-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-col flex-1 min-h-[450px]">
            <h2 className="text-sm font-bold text-slate-900 mb-3 uppercase tracking-wider flex items-center gap-2">
              <Upload size={16} className="text-blue-600 stroke-[2.5]" />
              Document sync
            </h2>
            
            {/* Ephemeral Warning Note */}
            <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-[10px] md:text-[11px] text-amber-800 mb-4 flex gap-2 items-start shadow-sm">
              <Info size={16} className="text-amber-600 shrink-0 mt-0.5" />
              <div>
                <span className="font-bold">Render Free Tier Notice:</span> Due to Render's ephemeral filesystem, uploaded files and FAISS vector indices are stored in local memory/disk and will be cleared when the server spins down or restarts.
              </div>
            </div>
            
            {/* Drag & Drop Area */}
            <div 
              onDragEnter={handleDrag}
              onDragOver={handleDrag}
              onDragLeave={handleDrag}
              onDrop={handleDrop}
              onClick={triggerFileInput}
              className={`border-2 border-dashed rounded-xl flex-1 min-h-[160px] max-h-[220px] flex flex-col items-center justify-center p-6 text-center transition-all cursor-pointer bg-slate-50/50 ${
                dragActive ? "border-blue-500 bg-blue-50/20 scale-[0.99]" : "border-slate-200 hover:border-blue-400"
              }`}
            >
              <input 
                ref={fileInputRef}
                type="file" 
                className="hidden"
                accept=".pdf,.docx,.txt"
                onChange={handleFileInputChange}
              />
              
              {uploading ? (
                <div className="flex flex-col items-center">
                  <Loader2 size={36} className="text-blue-600 animate-spin mb-3 stroke-[2.5]" />
                  <p className="text-sm font-bold text-slate-800">Uploading and Indexing...</p>
                  <p className="text-[11px] text-slate-400 mt-1">Chunking, parsing, and vectorizing</p>
                </div>
              ) : (
                <div className="flex flex-col items-center">
                  <Upload size={36} className="text-slate-400 mb-3 stroke-[1.5]" />
                  <p className="text-sm font-bold text-slate-800">Drag & drop files here</p>
                  <p className="text-[11px] text-slate-400 mt-1">Supports PDF, DOCX, TXT up to 10MB</p>
                  <button className="mt-4 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-[11px] font-bold rounded-lg transition-all shadow-sm hover:shadow-md">
                    Choose Local File
                  </button>
                </div>
              )}
            </div>

            {/* Error / Success Banners */}
            {uploadError && (
              <div className="mt-3 bg-rose-50 border border-rose-100 rounded-xl p-3 text-xs text-rose-800 flex gap-2.5 items-start">
                <AlertCircle size={16} className="text-rose-600 shrink-0 mt-0.5" />
                <span className="font-medium">{uploadError}</span>
              </div>
            )}
            
            {uploadSuccess && (
              <div className="mt-3 bg-emerald-50 border border-emerald-100 rounded-xl p-3 text-xs text-emerald-800 flex gap-2.5 items-start">
                <CheckCircle2 size={16} className="text-emerald-600 shrink-0 mt-0.5" />
                <span className="font-medium">{uploadSuccess}</span>
              </div>
            )}

            {/* List of uploaded files */}
            <div className="mt-6 border-t border-slate-100 pt-4 flex-1 flex flex-col">
              <h3 className="text-[11px] font-bold text-slate-400 uppercase tracking-widest mb-3 flex items-center justify-between">
                <span>Knowledge Base Library</span>
                <span className="bg-slate-100 px-2 py-0.5 rounded text-[10px] text-slate-500 font-mono">
                  {documents.length} Files
                </span>
              </h3>
              
              {loadingDocs ? (
                <div className="flex justify-center py-10">
                  <Loader2 size={24} className="text-slate-400 animate-spin" />
                </div>
              ) : documents.length === 0 ? (
                <div className="text-xs text-slate-400 italic bg-slate-50 p-6 rounded-xl border border-slate-150 text-center flex flex-col items-center justify-center flex-1">
                  <Info size={20} className="text-slate-300 mb-2" />
                  <span>No documents indexed. Upload files above to ground the AI.</span>
                </div>
              ) : (
                <div className="space-y-3 overflow-y-auto max-h-[300px] pr-1 flex-1">
                  {documents.map((doc) => (
                    <div 
                      key={doc.document_id} 
                      className="border border-slate-150 bg-slate-50/50 hover:bg-slate-50 rounded-xl p-3 flex items-center justify-between gap-3 hover:border-slate-300 transition-all shadow-sm"
                    >
                      <div className="flex items-start gap-3 min-w-0 flex-1">
                        <div className="p-2 bg-blue-50 text-blue-600 rounded-lg shrink-0 mt-0.5">
                          <FileText size={16} />
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="text-xs font-bold text-slate-800 truncate" title={doc.filename}>
                            {doc.filename}
                          </p>
                          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 mt-1 text-[10px] text-slate-400 font-medium">
                            <span>{formatBytes(doc.file_size)}</span>
                            <span>•</span>
                            <span>{formatTimestamp(doc.upload_timestamp)}</span>
                            <span>•</span>
                            <span className="font-semibold text-slate-500">{doc.number_of_chunks} chunks</span>
                          </div>
                        </div>
                      </div>
                      
                      {/* Actions & Status */}
                      <div className="flex items-center gap-2">
                        {doc.status === "processed" && (
                          <button
                            disabled={deletingId !== null}
                            onClick={() => handleDeleteDocument(doc.document_id, doc.filename)}
                            className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition-colors disabled:opacity-30 disabled:cursor-not-allowed"
                            title="Delete Document"
                          >
                            {deletingId === doc.document_id ? (
                              <Loader2 size={14} className="animate-spin text-rose-600" />
                            ) : (
                              <Trash2 size={14} />
                            )}
                          </button>
                        )}
                        {doc.status === "processing" && (
                          <span className="bg-blue-50 text-blue-700 text-[10px] px-2.5 py-0.5 rounded-full font-bold border border-blue-100 flex items-center gap-1 animate-pulse">
                            <RefreshCw size={10} className="animate-spin" /> Ingestion
                          </span>
                        )}
                        {doc.status === "uploaded" && (
                          <span className="bg-amber-50 text-amber-700 text-[10px] px-2.5 py-0.5 rounded-full font-bold border border-amber-100 flex items-center gap-1">
                            <Clock size={10} /> Queued
                          </span>
                        )}
                        {doc.status === "failed" && (
                          <div className="flex items-center gap-1.5">
                            <span 
                              className="bg-rose-50 text-rose-700 text-[10px] px-2.5 py-0.5 rounded-full font-bold border border-rose-100 cursor-help"
                              title={doc.error_message || "Processing failed"}
                            >
                              Error
                            </span>
                            <button
                              disabled={deletingId !== null}
                              onClick={() => handleDeleteDocument(doc.document_id, doc.filename)}
                              className="p-1.5 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-rose-50 transition-colors"
                            >
                              <Trash2 size={14} />
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </section>

        {/* Right Column: Chat Box & Source References */}
        <section className="lg:col-span-2 flex flex-col gap-6">
          
          {/* Chat Panel */}
          <div className="bg-white rounded-2xl border border-slate-200 flex flex-col h-[500px] shadow-sm overflow-hidden">
            
            {/* Chat Box Header */}
            <div className="px-5 py-3.5 border-b border-slate-150 bg-white flex items-center justify-between">
              <div className="flex items-center gap-2">
                <MessageSquare size={16} className="text-blue-600 stroke-[2.5]" />
                <h2 className="text-xs font-bold text-slate-900 uppercase tracking-wider">
                  Grounded Chat Console
                </h2>
              </div>
              <div className="flex items-center gap-2">
                <button
                  disabled={messages.length <= 1}
                  onClick={() => setMessages([
                    {
                      id: "welcome",
                      sender: "assistant",
                      text: "Hello! I am your AI Knowledge Assistant. Upload company files, and I can answer your questions based only on your document base.",
                      timestamp: new Date()
                    }
                  ])}
                  className="text-[10px] font-bold text-slate-400 hover:text-slate-600 px-2.5 py-1 rounded border border-slate-200 bg-slate-50/50 hover:bg-slate-50 transition-all disabled:opacity-40"
                >
                  Clear History
                </button>
                <span className="text-[9px] tracking-wider px-2.5 py-1 bg-emerald-50 text-emerald-700 border border-emerald-100 font-extrabold rounded uppercase flex items-center gap-1 shadow-sm">
                  <ShieldAlert size={10} className="fill-emerald-50" /> Safe RAG Mode
                </span>
              </div>
            </div>

            {/* Message Area */}
            <div className="flex-1 p-5 overflow-y-auto space-y-4 bg-slate-50/30 flex flex-col">
              {messages.map((msg) => (
                <div 
                  key={msg.id} 
                  className={`flex gap-3 max-w-[85%] ${
                    msg.sender === "user" ? "self-end flex-row-reverse" : "self-start"
                  }`}
                >
                  {/* Sender Icon */}
                  <div className={`p-2 rounded-xl shrink-0 h-8 w-8 flex items-center justify-center font-bold text-xs ${
                    msg.sender === "user" ? "bg-blue-600 text-white" : "bg-white border border-slate-200 shadow-sm"
                  }`}>
                    {msg.sender === "user" ? "U" : "AI"}
                  </div>
                  
                  {/* Text bubble */}
                  <div 
                    className={`text-xs p-3.5 rounded-2xl shadow-sm leading-relaxed ${
                      msg.sender === "user" 
                        ? "bg-blue-600 text-white rounded-tr-none font-medium" 
                        : "bg-white border border-slate-200 text-slate-800 rounded-tl-none"
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{msg.text}</p>
                    
                    {/* Render mini-sources references directly inside chat message card */}
                    {msg.sources && msg.sources.length > 0 && (
                      <div className="mt-3.5 pt-3 border-t border-slate-100 flex flex-wrap gap-1.5">
                        <span className="text-[9px] text-slate-400 font-bold w-full uppercase tracking-widest">Retrieved sources:</span>
                        {msg.sources.map((src, i) => (
                          <span 
                            key={i} 
                            className="bg-slate-100 text-slate-600 border border-slate-200 text-[10px] px-2.5 py-0.5 rounded font-bold flex items-center gap-1"
                            title={`Match confidence: ${(src.relevance_score ? src.relevance_score * 100 : 0).toFixed(1)}%`}
                          >
                            <FileText size={10} className="text-blue-500" /> {src.filename}
                            {src.page_number && ` (Pg. ${src.page_number})`}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))}
              
              {queryLoading && (
                <div className="self-start flex gap-3 max-w-[85%] items-center">
                  <div className="p-2 rounded-xl shrink-0 h-8 w-8 bg-white border border-slate-200 shadow-sm flex items-center justify-center font-bold text-xs">
                    AI
                  </div>
                  <div className="bg-white border border-slate-200 text-slate-600 text-xs p-3.5 rounded-2xl rounded-tl-none shadow-sm flex items-center gap-2.5">
                    <Loader2 size={16} className="text-blue-600 animate-spin stroke-[2.5]" />
                    <span>Searching FAISS vector database & generating answer...</span>
                  </div>
                </div>
              )}
              
              {queryError && (
                <div className="self-center bg-rose-50 border border-rose-100 text-rose-800 rounded-xl px-4 py-2.5 text-xs flex gap-2 items-center shadow-sm">
                  <ShieldAlert className="text-rose-600" size={16} />
                  <span className="font-semibold">{queryError}</span>
                </div>
              )}
              
              <div ref={messagesEndRef} />
            </div>

            {/* Input Box Form */}
            <form onSubmit={handleSendQuery} className="p-4 border-t border-slate-150 bg-white flex gap-2">
              <input
                type="text"
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                placeholder={documents.length === 0 ? "Upload documents first to unlock chat console..." : "Ask a question about your documents..."}
                disabled={queryLoading || backendStatus === "unavailable" || documents.length === 0}
                className="flex-1 bg-slate-50 border border-slate-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 disabled:opacity-60 disabled:cursor-not-allowed"
              />
              <button
                type="submit"
                disabled={!inputText.trim() || queryLoading || backendStatus === "unavailable" || documents.length === 0}
                className="px-5 py-2.5 bg-blue-600 text-white text-xs font-bold rounded-xl hover:bg-blue-700 transition-all disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-1.5 shadow-md shadow-blue-500/10 hover:shadow-blue-500/25"
              >
                <Send size={12} /> Send
              </button>
            </form>
          </div>

          {/* Sources Section */}
          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
            <h2 className="text-sm font-bold text-slate-900 mb-3 uppercase tracking-wider flex items-center gap-2">
              <BookOpen size={16} className="text-blue-600 stroke-[2.5]" />
              Detailed References Context
            </h2>
            
            {!latestAssistantMessage ? (
              <div className="text-xs text-slate-400 italic bg-slate-50/50 p-4 rounded-xl border border-dashed border-slate-200 text-center">
                Citations for the latest query will be rendered here.
              </div>
            ) : !latestAssistantMessage.sources || latestAssistantMessage.sources.length === 0 ? (
              <div className="text-xs text-amber-700 italic bg-amber-50/50 p-4 rounded-xl border border-amber-200 text-center flex items-center justify-center gap-2">
                <HelpCircle size={16} className="shrink-0" />
                <span>No source chunks met the relevance threshold. Gemini was not queried to prevent hallucinations.</span>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {latestAssistantMessage.sources.map((src, i) => (
                  <div key={i} className="border border-slate-150 bg-slate-50/50 p-4 rounded-xl flex flex-col justify-between hover:border-slate-300 hover:bg-slate-50 transition-all shadow-sm">
                    <div>
                      <div className="flex items-center justify-between text-xs font-bold text-slate-700">
                        <span className="truncate pr-2" title={src.filename}>{src.filename}</span>
                        {src.relevance_score && (
                          <span className="text-blue-600 bg-blue-50 text-[10px] px-2 py-0.5 rounded border border-blue-100 font-mono font-bold">
                            Match: {(src.relevance_score * 100).toFixed(1)}%
                          </span>
                        )}
                      </div>
                      <div className="mt-2 text-[10px] text-slate-400 font-bold tracking-wider uppercase flex items-center gap-1.5">
                        <span>Doc ID: {src.document_id.substring(0, 8)}</span>
                        <span>•</span>
                        <span>Chunk: {src.chunk_id.split("_")[1]}</span>
                      </div>
                    </div>
                    <div className="mt-3 flex items-center justify-between text-[10px] text-slate-500 border-t border-slate-150/70 pt-2 font-semibold">
                      <span>{src.page_number ? `Page: ${src.page_number}` : "TXT Source"}</span>
                      <span className="text-emerald-600 flex items-center gap-1 font-bold">
                        <Check size={10} className="stroke-[3]" /> Grounded Source
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

        </section>

      </main>

      {/* Footer */}
      <footer className="bg-slate-900 text-slate-400 text-xs text-center py-4 border-t border-slate-800">
        <p>© 2026 AI-Powered Knowledge Assistant (RAG). Built for Internship Portfolio.</p>
      </footer>
    </div>
  );
}
