"use client";
import { useEffect, useRef, useState, useCallback } from "react";
import { api, ChatMessageOut, ModelInfo } from "@/lib/api";
import { Upload, Image as ImageIcon, Paperclip, Send, Square, Trash2, Save } from "lucide-react";
import { UploadedFile, IMAGE_MIME_TYPES, FILE_MIME_TYPES, validateFile, processFile, formatFileSize } from "@/lib/upload";
import { UploadPreview, DropZoneOverlay } from "./UploadPreview";
import { MarkdownText } from "./MarkdownText";

type PdfjsText = { getTextContent: () => Promise<{ items: { str: string }[] }> };
type PdfjsDoc = { numPages: number; getPage: (n: number) => Promise<PdfjsText> };

async function extractPdfText(file: File): Promise<string> {
  const pdfjs = await import("pdfjs-dist");
  const worker = await import("pdfjs-dist/build/pdf.worker.mjs");
  pdfjs.GlobalWorkerOptions.workerSrc = worker.default || "";
  const arrayBuffer = await file.arrayBuffer();
  const loadingTask = pdfjs.getDocument({ data: arrayBuffer });
  const doc = (await loadingTask.promise) as unknown as PdfjsDoc;
  const pages: string[] = [];
  for (let i = 1; i <= doc.numPages; i++) {
    const page = await doc.getPage(i);
    const content = await page.getTextContent();
    const text = content.items.map((item: { str: string }) => item.str).join(" ");
    pages.push(text);
  }
  return pages.join("\n\n");
}

interface Message {
  role: string;
  content: string;
  streaming?: boolean;
}

export function BrainstormPanel({ projectId, onSaveContext }: { projectId: number; onSaveContext: (content: string) => Promise<void> }) {
  const [provider, setProvider] = useState("auto");
  const [model, setModel] = useState("auto");
  const [availableModels, setAvailableModels] = useState<ModelInfo[]>([]);
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [parsing, setParsing] = useState(false);
  const [pdfText, setPdfText] = useState<string | null>(null);
  const [pdfName, setPdfName] = useState<string>("");
  const [uploads, setUploads] = useState<UploadedFile[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const [processingUpload, setProcessingUpload] = useState(false);
  const abortRef = useRef<(() => void) | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const dropZoneRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api<ModelInfo[]>("/models")
      .then(setAvailableModels)
      .catch(() => {});
  }, []);

  useEffect(() => {
    api<ChatMessageOut[]>(`/projects/${projectId}/chat/messages`)
      .then(msgs => {
        const brainstormMsgs = msgs.filter(m => m.agent === "brainstorm");
        if (brainstormMsgs.length > 0) {
          setMessages(brainstormMsgs.map(m => ({ role: m.role, content: m.content })));
        }
      })
      .catch(console.error);
  }, [projectId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  function cancelStream() {
    if (abortRef.current) {
      abortRef.current();
      abortRef.current = null;
    }
    setStreaming(false);
  }

  async function send() {
    setError(null);
    setStreaming(true);
    const userMsg = message || (uploads.length > 0 ? "Please analyze the attached files." : "");
    if (!userMsg && uploads.length === 0) { setStreaming(false); return; }

    const displayMsg = uploads.length > 0
      ? `${userMsg}\n[Attachments: ${uploads.map(u => u.name).join(", ")}]`
      : userMsg;
    setMessages(prev => [...prev, { role: "user", content: displayMsg }]);
    setMessage("");
    setMessages(prev => [...prev, { role: "assistant", content: "", streaming: true }]);

    const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "/api";
    const useMultimodal = uploads.length > 0;
    const url = useMultimodal
      ? `${API_BASE}/projects/${projectId}/chat/multimodal/stream`
      : `${API_BASE}/projects/${projectId}/chat/brainstorm/stream`;

    try {
      const body = useMultimodal
        ? JSON.stringify({
            message: userMsg,
            provider,
            model,
            agent: "brainstorm",
            workflow_step: "brainstorm",
            attachments: uploads.map(u => ({ type: u.type, mime_type: u.mime_type, data: u.data })),
          })
        : JSON.stringify({ message: userMsg, provider, model });

      setUploads([]);

      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body,
      });

      if (!response.ok) {
        const text = await response.text();
        throw new Error(text || `HTTP ${response.status}`);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error("No response body");

      const decoder = new TextDecoder();
      let buffer = "";

      abortRef.current = () => { reader.cancel(); };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        let currentEvent = "";
        for (const line of lines) {
          if (!line.trim()) { currentEvent = ""; continue; }
          if (line.startsWith("event: ")) { currentEvent = line.slice(7).trim(); continue; }
          if (line.startsWith("data: ")) {
            const data = line.slice(6);
            try {
              const parsed = JSON.parse(data);
              if (currentEvent === "chunk" && parsed.text) {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    return [...prev.slice(0, -1), { ...last, content: last.content + parsed.text, streaming: true }];
                  }
                  return prev;
                });
              } else if (currentEvent === "done" && parsed.full_response !== undefined) {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    return [...prev.slice(0, -1), { ...last, content: parsed.full_response, streaming: false }];
                  }
                  return prev;
                });
              } else if (currentEvent === "error" && parsed.error) {
                setError(parsed.error);
              }
            } catch {}
          }
        }
      }
    } catch (err: any) {
      setError(err.message || "Failed to stream response");
      setMessages(prev => prev.filter((m, i) => !(i === prev.length - 1 && m.streaming)));
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  }

  const fullConversation = messages
    .filter(m => m.content.trim())
    .map(m => m.content)
    .join("\n\n---\n\n");

  async function saveAsContext() {
    if (!fullConversation.trim()) return;
    setSaving(true);
    try {
      await onSaveContext(fullConversation);
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    } catch (err: any) {
      setError(err.message || "Failed to save");
    } finally {
      setSaving(false);
    }
  }

  async function clearBrainstorm() {
    try {
      await api(`/projects/${projectId}/chat/brainstorm/messages`, { method: "DELETE" });
    } catch (e) {
      // ignore — still clear locally
    }
    setMessages([]);
  }

  const addFiles = useCallback(async (files: FileList | File[]) => {
    const fileArr = Array.from(files);
    for (const file of fileArr) {
      const err = validateFile(file);
      if (err) { setError(err); continue; }
      setError(null);
      setProcessingUpload(true);

      if (file.type === "application/pdf") {
        setParsing(true);
        setPdfName(file.name);
        try {
          const text = await extractPdfText(file);
          setPdfText(text.trim() ? text : null);
        } catch {
          setPdfText(null);
        } finally {
          setParsing(false);
        }
      }

      try {
        const uploaded = await processFile(file);
        setUploads(prev => [...prev, uploaded]);
      } catch (e: any) {
        setError(e.message || "Failed to process file");
      }
    }
    setProcessingUpload(false);
  }, []);

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    await addFiles(files);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  async function handleImageUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    await addFiles(files);
    if (imageInputRef.current) imageInputRef.current.value = "";
  }

  function removeUpload(idx: number) {
    setUploads(prev => prev.filter((_, i) => i !== idx));
  }

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      addFiles(e.dataTransfer.files);
    }
  }

  function handleDragOver(e: React.DragEvent) {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(true);
  }

  function handleDragLeave(e: React.DragEvent) {
    e.preventDefault();
    e.stopPropagation();
    if (e.target === dropZoneRef.current) setDragOver(false);
  }

  function handlePaste(e: React.ClipboardEvent) {
    const items = e.clipboardData?.items;
    if (!items) return;
    const imageFiles: File[] = [];
    for (const item of items) {
      if (item.type.startsWith("image/")) {
        const file = item.getAsFile();
        if (file) imageFiles.push(file);
      }
    }
    if (imageFiles.length > 0) {
      e.preventDefault();
      addFiles(imageFiles);
    }
  }

  function autoResize() {
    const ta = textareaRef.current;
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(ta.scrollHeight, 120) + "px";
  }

  async function savePdfAsContext() {
    if (!pdfText?.trim()) return;
    setSaving(true);
    try {
      await onSaveContext(`# Uploaded: ${pdfName}\n\n${pdfText}`);
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
      setPdfText(null);
      setPdfName("");
    } catch (err: any) {
      setError(err.message || "Failed to save");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div className="shrink-0 border-b border-line bg-amber-50/40 px-3 py-1.5">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-amber-600"></span>
          <select
            className="input px-1.5 py-0.5 text-[11px] text-muted"
            value={`${provider}/${model}`}
            onChange={e => {
              const val = e.target.value;
              if (val === "auto/auto") {
                setProvider("auto");
                setModel("auto");
              } else {
                const [p, ...m] = val.split("/");
                setProvider(p);
                setModel(m.join("/"));
              }
            }}
            disabled={streaming}
            title="Model selection — Auto picks the best model for brainstorming"
          >
            <option value="auto/auto">Auto (step-aware)</option>
            {availableModels.map(m => (
              <option key={`${m.provider}/${m.model}`} value={`${m.provider}/${m.model}`}>{m.label}</option>
            ))}
          </select>
          <span className="ml-auto text-[11px] font-medium text-amber-700">Brainstorm Mode</span>
        </div>
      </div>
      <div
        ref={dropZoneRef}
        className="relative flex-1 space-y-2 overflow-y-auto p-2.5"
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onPaste={handlePaste}
      >
        <DropZoneOverlay visible={dragOver} />
        {messages.length === 0 && !pdfText && uploads.length === 0 && (
          <div className="studio-card border-amber-200/60 p-3">
            <div className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-amber-600"></span>
              <div className="text-sm font-medium">Brainstorm freely</div>
            </div>
            <p className="mt-1 text-xs text-muted">
              Explore ideas, ask questions, and think out loud. Upload a PDF or image for AI analysis, or chat with AI. When you're ready, save as context for your project brief and AI chats.
            </p>
            <div className="mt-2 flex gap-2">
              <button className="flex items-center gap-1.5 rounded-lg border border-line bg-white/60 px-2.5 py-1.5 text-[11px] text-muted hover:text-ink hover:border-accent transition-colors" onClick={() => fileInputRef.current?.click()}>
                <Paperclip className="h-3.5 w-3.5" /> Attach File
              </button>
              <button className="flex items-center gap-1.5 rounded-lg border border-line bg-white/60 px-2.5 py-1.5 text-[11px] text-muted hover:text-ink hover:border-accent transition-colors" onClick={() => imageInputRef.current?.click()}>
                <ImageIcon className="h-3.5 w-3.5" /> Upload Image
              </button>
            </div>
          </div>
        )}
        <UploadPreview uploads={uploads} onRemove={removeUpload} />
        {pdfText && (
          <div className="studio-card p-3">
            <div className="flex items-center justify-between">
              <div className="text-xs font-medium">{pdfName}</div>
              <button className="text-[10px] text-muted hover:text-ink" onClick={() => { setPdfText(null); setPdfName(""); }}>Dismiss</button>
            </div>
            <div className="mt-2 max-h-[200px] overflow-y-auto rounded bg-stonepanel/40 p-2 text-[11px] leading-4 text-muted whitespace-pre-wrap">{pdfText.slice(0, 3000)}{pdfText.length > 3000 ? "..." : ""}</div>
            <div className="mt-2 flex gap-2">
              <button className="studio-button text-[11px] px-2.5 py-1" onClick={savePdfAsContext} disabled={saving}>
                {saving ? "Saving..." : saved ? "✓ Saved" : "Save as context"}
              </button>
            </div>
          </div>
        )}
        {messages.map((m, idx) => (
          <div key={idx} className={`rounded-lg p-2.5 ${m.role === "user" ? "bg-ink text-paper" : "bg-white/70"}`}>
            <div className="flex items-center gap-2 text-[10px] uppercase tracking-wider opacity-50">
              {m.role === "user" ? "You" : "AI"}
              {m.streaming && <span className="inline-flex items-center gap-1"><span className="h-1 w-1 animate-pulse rounded-full bg-emerald-500"></span></span>}
            </div>
            {m.role === "assistant"
              ? <MarkdownText content={m.content} className="mt-1 text-xs" />
              : <pre className="mt-1 whitespace-pre-wrap font-sans text-xs leading-5">{m.content}</pre>
            }
          </div>
        ))}
        {error && <div className="rounded-lg bg-red-50 p-2.5 text-xs text-red-700">{error}</div>}
        <div ref={messagesEndRef} />
      </div>
      <div className="shrink-0 border-t border-line bg-paper p-2">
        <div className="mb-1.5 flex items-center gap-2">
          <input ref={fileInputRef} type="file" accept=".pdf,image/png,image/jpeg,image/webp,image/gif,text/plain" onChange={handleFileUpload} className="hidden" />
          <input ref={imageInputRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif" onChange={handleImageUpload} className="hidden" />
          <button className="flex items-center gap-1 text-[11px] text-muted hover:text-ink px-2.5 py-1" onClick={() => fileInputRef.current?.click()} disabled={parsing || processingUpload || streaming}>
            <Paperclip className="h-3.5 w-3.5" />
            {parsing || processingUpload ? "Processing..." : "Attach"}
          </button>
          <button className="flex items-center gap-1 text-[11px] text-muted hover:text-ink px-2.5 py-1" onClick={() => imageInputRef.current?.click()} disabled={streaming || processingUpload}>
            <ImageIcon className="h-3.5 w-3.5" />
            Image
          </button>
          {messages.length > 0 && !streaming && (
            <>
              <button className="flex items-center gap-1 studio-button text-[11px] px-2.5 py-1" onClick={saveAsContext} disabled={saving || !fullConversation.trim()}>
                <Save className="h-3 w-3" />
                {saving ? "Saving..." : saved ? "Saved" : "Save as context"}
              </button>
              <button className="flex items-center gap-1 text-[11px] text-muted hover:text-ink px-2.5 py-1" onClick={clearBrainstorm}>
                <Trash2 className="h-3 w-3" />
                Clear
              </button>
            </>
          )}
          {processingUpload && (
            <span className="text-[10px] text-muted animate-pulse">Processing upload...</span>
          )}
        </div>
        <div className="flex gap-2">
          <textarea
            ref={textareaRef}
            className="input min-h-[40px] max-h-[100px] py-1.5 text-sm resize-none"
            value={message}
            onChange={e => { setMessage(e.target.value); autoResize(); }}
            disabled={streaming}
            onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
            onPaste={handlePaste}
            placeholder={uploads.length > 0 ? "Describe what you want AI to analyze (or just press Send)..." : "Brainstorm anything..."}
          />
          {streaming ? (
            <button className="studio-button self-end bg-red-600 hover:bg-red-700 px-3 py-1.5 text-xs flex items-center gap-1" onClick={cancelStream}>
              <Square className="h-3 w-3" /> Stop
            </button>
          ) : (
            <button className="studio-button self-end px-3 py-1.5 text-xs flex items-center gap-1" onClick={send} disabled={!message.trim() && uploads.length === 0}>
              <Send className="h-3 w-3" /> Send
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
