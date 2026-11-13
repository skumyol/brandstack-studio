"use client";
import { useEffect, useRef, useState, useCallback } from "react";
import { responseError, api, ChatMessageOut, ModelInfo } from "@/lib/api";
import { Upload, Image as ImageIcon, Paperclip, Send, Square, Trash2, Save } from "lucide-react";
import { UploadedFile, IMAGE_MIME_TYPES, FILE_MIME_TYPES, validateFile, processFile, formatFileSize } from "@/lib/upload";
import { UploadPreview, DropZoneOverlay } from "./UploadPreview";
import { MarkdownText } from "./MarkdownText";
import { ModelPicker } from "./ModelPicker";
import { AIConnectionNotice, useAIConnection } from "./AIConnectionNotice";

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
  preview?: boolean;
}

export function BrainstormPanel({ projectId, onSaveContext }: { projectId: number; onSaveContext: (content: string) => Promise<void> }) {
  const connection = useAIConnection();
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
  const [confirmClear, setConfirmClear] = useState(false);
  const [clearing, setClearing] = useState(false);
  const clearPending = useRef(false);
  const sendingRef = useRef(false);
  const shouldScroll = useRef(true);
  const scrollBox = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<(() => void) | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const dropZoneRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => () => { abortRef.current?.(); }, [projectId]);

  useEffect(() => {
    api<ModelInfo[]>("/models")
      .then(setAvailableModels)
      .catch(() => {});
  }, []);

  useEffect(() => {
    let cancelled = false;
    api<ChatMessageOut[]>(`/projects/${projectId}/chat/messages`)
      .then(msgs => {
        if (cancelled || sendingRef.current) return;
        const brainstormMsgs = msgs.filter(m => m.agent === "brainstorm");
        if (brainstormMsgs.length > 0) {
          setMessages(current => current.length ? current : brainstormMsgs.map(m => ({ role: m.role, content: m.content, preview: m.provider === "mock" })));
        }
      })
      .catch(console.error);
    return () => { cancelled = true; };
  }, [projectId]);

  useEffect(() => {
    if (messages.length && shouldScroll.current && scrollBox.current) scrollBox.current.scrollTop = scrollBox.current.scrollHeight;
  }, [messages]);

  function cancelStream() {
    if (abortRef.current) {
      abortRef.current();
      abortRef.current = null;
    }
    setStreaming(false);
    setMessages(prev => prev.map(m => m.streaming ? { ...m, streaming: false } : m));
  }

  async function send() {
    if (sendingRef.current || clearPending.current || processingUpload || parsing) return;
    sendingRef.current = true;
    shouldScroll.current = true;
    setStreaming(true);
    try {
    setError(null);
    setStreaming(true);
    const userMsg = message || (uploads.length > 0 ? "Please analyze the attached files." : "");
    if (!userMsg && uploads.length === 0) { setStreaming(false); return; }

    const displayMsg = uploads.length > 0
      ? `${userMsg}\n[Attachments: ${uploads.map(u => u.name).join(", ")}]`
      : userMsg;
    setMessages(prev => [...prev, { role: "user", content: displayMsg }]);
    setMessage("");
    setMessages(prev => [...prev, { role: "assistant", content: "", streaming: true, preview: provider === "mock" || connection.state === "preview" && provider === "auto" }]);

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

      const abortController = new AbortController();
      abortRef.current = () => abortController.abort();
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body,
        signal: abortController.signal,
      });

      if (!response.ok) {
        throw await responseError(response);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error("No response body");

      const decoder = new TextDecoder();
      let buffer = "";
      let currentEvent = "";

      abortRef.current = () => { abortController.abort(); void reader.cancel(); };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.trim()) { currentEvent = ""; continue; }
          if (line.startsWith("event: ")) { currentEvent = line.slice(7).trim(); continue; }
          if (line.startsWith("data: ")) {
            const data = line.slice(6);
            try {
              const parsed = JSON.parse(data);
              if (currentEvent === "metadata" && parsed.provider) {
                setMessages(previous => previous.map((item,index) => index === previous.length-1 && item.role === "assistant" ? {...item,preview:parsed.provider === "mock"} : item));
              } else if (currentEvent === "chunk" && parsed.text) {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    return [...prev.slice(0, -1), { ...last, content: last.content + parsed.text, streaming: true }];
                  }
                  return prev;
                });
              } else if (currentEvent === "done" && parsed.full_response !== undefined) {
                setUploads(prev => prev.filter(item => !uploads.includes(item)));
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    return [...prev.slice(0, -1), { ...last, content: parsed.full_response, streaming: false }];
                  }
                  return prev;
                });
              } else if (currentEvent === "error" && parsed.error) {
                setError(parsed.error);
                setMessage(userMsg);
                setMessages(prev => prev.filter(m => !m.streaming || m.content.trim()).map(m => m.streaming ? { ...m, streaming: false } : m));
              }
            } catch {}
          }
        }
      }
    } catch (err: any) {
      if (err.name !== "AbortError") { setError(err.message || "Failed to stream response. Try again."); setMessage(userMsg); }
      setMessages(prev => prev.map(m => m.streaming ? { ...m, streaming: false } : m));
    } finally {
      setMessages(prev => prev.map(m => m.streaming ? { ...m, streaming: false } : m));
      setStreaming(false);
      abortRef.current = null;
    }
    } finally { sendingRef.current = false; setStreaming(false); }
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
    if (clearPending.current || sendingRef.current) return;
    clearPending.current = true;
    setClearing(true);
    try {
      await api(`/projects/${projectId}/chat/brainstorm/messages`, { method: "DELETE" });
      setMessages([]);
      setConfirmClear(false);
    } catch (e) {
      setError("Could not clear the brainstorm. Please try again.");
    } finally { clearPending.current = false; setClearing(false); }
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
    if (!streaming && e.dataTransfer.files && e.dataTransfer.files.length > 0) {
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
    if (streaming) return;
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
      <div className="shrink-0 border-b border-line bg-white px-4 py-3">
        <div className="workspace-toolbar">
          <span className="h-2 w-2 rounded-full bg-accent"></span>
          <ModelPicker
            provider={provider}
            model={model}
            models={availableModels}
            disabled={streaming}
            title="Model selection. Auto picks the best model for brainstorming"
            onChange={(p, m) => { setProvider(p); setModel(m); }}
          />
          <span className="ml-auto text-xs font-medium text-accent">Brainstorm mode</span>
        </div>
      </div>
      <AIConnectionNotice state={connection.state} onRetry={connection.retry} />
      <div
        ref={node => { dropZoneRef.current = node; scrollBox.current = node; }}
        onScroll={() => { const box = scrollBox.current; if (box) shouldScroll.current = box.scrollHeight - box.scrollTop - box.clientHeight < 100; }}
        className="workspace-scroll relative min-h-0 flex-1 space-y-4 overflow-y-auto p-4 sm:p-6"
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onPaste={handlePaste}
      >
        <DropZoneOverlay visible={dragOver} />
        {messages.length === 0 && !pdfText && uploads.length === 0 && (
          <div className="mx-auto max-w-xl py-5 sm:py-12">
            <p className="label mb-5">Room to explore</p>
            <h2 className="display-title text-4xl sm:text-5xl">Every good strategy<br />starts with a question.</h2>
            <p className="mt-5 max-w-md text-sm leading-6 text-muted">Share a first thought, bring in a reference, or challenge an assumption. Save the useful discoveries as context for your project.</p>
            <div className="mt-7 grid gap-2">
              {["What makes this brand worth choosing?", "Help me find an unexpected positioning territory.", "Challenge the assumptions in my brief."].map(prompt => <button key={prompt} className="rounded-md border border-line bg-white px-4 py-3 text-left text-sm transition-colors hover:border-accent hover:bg-stonepanel" onClick={() => { setMessage(prompt); textareaRef.current?.focus(); }}>{prompt}<span className="float-right ml-2 text-accent" aria-hidden="true">↗</span></button>)}
            </div>
            <div className="mt-5 flex flex-wrap gap-3"><button className="inline-flex min-h-11 items-center gap-2 text-sm text-accent hover:underline" onClick={() => fileInputRef.current?.click()}><Paperclip size={16} />Attach a reference</button><button className="inline-flex min-h-11 items-center gap-2 text-sm text-accent hover:underline" onClick={() => imageInputRef.current?.click()}><ImageIcon size={16} />Bring in an image</button></div>
          </div>
        )}
        <UploadPreview uploads={uploads} onRemove={removeUpload} disabled={streaming} />
        {pdfText && (
          <div className="studio-card p-3">
            <div className="flex items-center justify-between">
              <div className="text-xs font-medium">{pdfName}</div>
              <button className="text-xs text-muted hover:text-ink" onClick={() => { setPdfText(null); setPdfName(""); }}>Dismiss</button>
            </div>
            <div className="mt-2 max-h-[200px] overflow-y-auto rounded bg-stonepanel/40 p-2 text-xs leading-4 text-muted whitespace-pre-wrap">{pdfText.slice(0, 3000)}{pdfText.length > 3000 ? "..." : ""}</div>
            <div className="mt-2 flex gap-2">
              <button className="studio-button text-xs px-2.5 py-1" onClick={savePdfAsContext} disabled={saving}>
                {saving ? "Saving…" : saved ? "✓ Saved" : "Save as context"}
              </button>
            </div>
          </div>
        )}
        {messages.map((m, idx) => (
          <div key={idx} className={`rounded-lg p-4 ${m.role === "user" ? "bg-stonepanel text-ink" : "bg-white"}`}>
            <div className="flex items-center gap-2 text-xs uppercase tracking-wider opacity-50">
              {m.role === "user" ? "You" : m.preview ? "Preview response" : "AI"}
              {m.streaming && <span className="inline-flex items-center gap-1"><span className="h-1 w-1 animate-pulse rounded-full bg-emerald-500"></span></span>}
            </div>
            {m.role === "assistant"
              ? <MarkdownText content={m.content} className="mt-3 text-sm" />
              : <pre className="mt-1 whitespace-pre-wrap font-sans text-sm leading-6">{m.content}</pre>
            }
          </div>
        ))}
        {error && <div role="alert" className="rounded-lg bg-red-50 p-2.5 text-xs text-red-700">{error}</div>}
        <div ref={messagesEndRef} />
      </div>
      <div className="shrink-0 border-t border-line bg-white p-3 sm:p-4">
        {confirmClear && <div className="mb-3 rounded-md border border-line bg-paper p-3 text-sm"><p>Clear this brainstorm history? Saved outputs will stay in your library.</p><div className="mt-2 flex gap-3"><button className="min-h-11 text-red-700" disabled={clearing || streaming} onClick={clearBrainstorm}>{clearing ? "Clearing…" : "Clear brainstorm"}</button><button className="min-h-11" disabled={clearing} onClick={() => setConfirmClear(false)}>Keep conversation</button></div></div>}
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <input ref={fileInputRef} type="file" accept=".pdf,image/png,image/jpeg,image/webp,image/gif,text/plain" onChange={handleFileUpload} className="hidden" />
          <input ref={imageInputRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif" onChange={handleImageUpload} className="hidden" />
          <button className="flex items-center gap-1 text-xs text-muted hover:text-ink px-2.5 py-1" onClick={() => fileInputRef.current?.click()} disabled={parsing || processingUpload || streaming}>
            <Paperclip className="h-3.5 w-3.5" />
            {parsing || processingUpload ? "Processing…" : "Attach"}
          </button>
          <button className="flex items-center gap-1 text-xs text-muted hover:text-ink px-2.5 py-1" onClick={() => imageInputRef.current?.click()} disabled={streaming || processingUpload}>
            <ImageIcon className="h-3.5 w-3.5" />
            Image
          </button>
          {messages.length > 0 && !streaming && (
            <>
              <button className="flex items-center gap-1 studio-button text-xs px-2.5 py-1" onClick={saveAsContext} disabled={saving || !fullConversation.trim()}>
                <Save className="h-3 w-3" />
                {saving ? "Saving…" : saved ? "Saved" : "Save as context"}
              </button>
              <button className="flex items-center gap-1 text-xs text-muted hover:text-ink px-2.5 py-1" onClick={() => setConfirmClear(true)} disabled={clearing}>
                <Trash2 className="h-3 w-3" />
                Clear
              </button>
            </>
          )}
          {processingUpload && (
            <span className="text-xs text-muted animate-pulse">Processing upload...</span>
          )}
        </div>
        <div className="flex gap-2">
          <textarea
            ref={textareaRef}
            className="input min-h-[64px] max-h-[140px] py-3 text-sm resize-none" aria-label="Brainstorm message"
            value={message}
            onChange={e => { setMessage(e.target.value); autoResize(); }}
            disabled={streaming}
            onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }}
            onPaste={handlePaste}
            placeholder={uploads.length > 0 ? "Describe what you want AI to analyze (or just press Send)..." : "Brainstorm anything..."}
          />
          {streaming ? (
            <button className="studio-button self-end bg-red-600 hover:bg-red-700 px-3 py-1.5 text-xs flex items-center gap-1" onClick={cancelStream}>
              <Square className="h-3 w-3" /> Stop
            </button>
          ) : (
            <button className="studio-button self-end px-3 py-1.5 text-xs flex items-center gap-1" onClick={send} disabled={clearing || processingUpload || parsing || (!message.trim() && uploads.length === 0)}>
              <Send className="h-3 w-3" /> Send
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
