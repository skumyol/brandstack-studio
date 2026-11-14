"use client";
import { useEffect, useRef, useState, useCallback, type ReactNode } from "react";
import { responseError, api, ChatMessageOut, ModelInfo } from "@/lib/api";
import { Upload, Image as ImageIcon, Paperclip, Send, Square, Trash2, Save } from "lucide-react";
import { UploadedFile, IMAGE_MIME_TYPES, FILE_MIME_TYPES, validateFile, processFile, formatFileSize } from "@/lib/upload";
import { UploadPreview, DropZoneOverlay } from "./UploadPreview";
import { MarkdownText } from "./MarkdownText";
import { ModelPicker } from "./ModelPicker";
import { AIConnectionNotice, useAIConnection } from "./AIConnectionNotice";
import { Message as AIMessage, MessageContent, MessageResponse } from "@/components/ai-elements/message";
import { Conversation, ConversationEmptyState, ConversationScrollButton } from "@/components/ai-elements/conversation";
import { Suggestion } from "@/components/ai-elements/suggestion";
import { PromptInput, PromptInputTextarea, PromptInputFooter, PromptInputTools, PromptInputButton, PromptInputSubmit } from "@/components/ai-elements/prompt-input";
import { ChatPreferences } from "./ChatPreferences";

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

export function BrainstormPanel({ projectId, toolbar, onSaveContext, onActivityChange }: { projectId: number; toolbar?: ReactNode; onSaveContext: (content: string) => Promise<void>; onActivityChange?: (active: boolean, stop: () => void) => void }) {
  const connection = useAIConnection();
  const [provider, setProvider] = useState("auto");
  const [model, setModel] = useState("auto");
  const [availableModels, setAvailableModels] = useState<ModelInfo[]>([]);
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [streaming, setStreaming] = useState(false);
  useEffect(() => {
    onActivityChange?.(streaming, cancelStream);
    return () => onActivityChange?.(false, () => {});
  }, [streaming, onActivityChange]);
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
      setError("Could not clear the brainstorm. Try again.");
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
      <div className="chat-toolbar">{toolbar || <p className="min-w-0 flex-1 truncate text-sm font-medium">Brainstorm</p>}<ChatPreferences disabled={streaming}><div className="space-y-2"><p className="text-sm font-medium">Model</p><ModelPicker provider={provider} model={model} models={availableModels} disabled={streaming} onChange={(p,m) => { setProvider(p); setModel(m); }}/></div></ChatPreferences></div>
      <AIConnectionNotice state={connection.state} onRetry={connection.retry} />
      <Conversation className="min-h-0" initial={false} resize="instant" aria-label="Brainstorm conversation" aria-live="off">
      {({ scrollRef, contentRef }) => <>
      <div
        ref={node => { dropZoneRef.current = node; scrollBox.current = node; scrollRef(node); }}
        onScroll={() => { const box = scrollBox.current; if (box) shouldScroll.current = box.scrollHeight - box.scrollTop - box.clientHeight < 100; }}
        className="workspace-scroll relative h-full min-h-0 overflow-y-auto"
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onPaste={handlePaste}
      >
        <div ref={contentRef} className="chat-reading space-y-7">
        <DropZoneOverlay visible={dragOver} />
        {messages.length === 0 && !pdfText && uploads.length === 0 && (
          <ConversationEmptyState className="chat-empty h-auto w-full min-h-0 items-start justify-start gap-2 p-0 py-5 text-left sm:py-7">
            <h2 className="display-title text-2xl">Find a direction worth exploring.</h2>
            <p className="max-w-md text-sm leading-6 text-muted">Test an idea or attach a reference. Save what helps as project context.</p>
            <div className="mt-4 flex w-full max-w-xl flex-col gap-2">{["What makes this brand worth choosing?", "Help me find an unexpected positioning territory."].map(prompt => <Suggestion key={prompt} suggestion={prompt} onClick={() => { setMessage(prompt); textareaRef.current?.focus(); }} className="h-auto min-h-11 justify-start whitespace-normal rounded-lg px-4 py-3 text-left font-normal" />)}</div>
            <details className="mt-3 text-sm text-muted"><summary className="cursor-pointer py-2">More ideas</summary><Suggestion suggestion="Challenge the assumptions in my brief." onClick={() => { setMessage("Challenge the assumptions in my brief."); textareaRef.current?.focus(); }} className="h-auto whitespace-normal rounded-lg text-left"/></details>
          </ConversationEmptyState>
        )}
        {pdfText && (
          <div className="studio-card p-3">
            <div className="flex items-center justify-between">
              <div className="text-xs font-medium">{pdfName}</div>
              <button className="text-xs text-muted hover:text-ink" onClick={() => { setPdfText(null); setPdfName(""); }}>Dismiss</button>
            </div>
            <div className="mt-2 max-h-[200px] overflow-y-auto rounded bg-stonepanel/40 p-2 text-xs leading-4 text-muted whitespace-pre-wrap">{pdfText.slice(0, 3000)}{pdfText.length > 3000 ? "..." : ""}</div>
            <div className="mt-2 flex gap-2">
              <button className="studio-button text-xs px-2.5 py-1" onClick={savePdfAsContext} disabled={saving}>
                {saving ? "Saving…" : saved ? "Saved" : "Save as context"}
              </button>
            </div>
          </div>
        )}
        {messages.map((m, idx) => (
          <AIMessage key={idx} from={m.role === "user" ? "user" : "assistant"} className="max-w-full"><MessageContent className="w-full overflow-visible">
            <div className="flex items-center gap-2 text-xs font-medium text-muted">
              {m.role === "user" ? "You" : m.preview ? "Preview response" : "AI"}
              {m.streaming && <span className="inline-flex items-center gap-1"><span className="h-1 w-1 animate-pulse rounded-full bg-emerald-500"></span></span>}
            </div>
            {m.role === "assistant"
              ? <MessageResponse className="chat-response mt-2" isAnimating={!!m.streaming} controls={false}>{m.content}</MessageResponse>
              : <pre className="mt-1 whitespace-pre-wrap font-sans text-sm leading-6">{m.content}</pre>
            }
          </MessageContent></AIMessage>
        ))}
        {error && <div role="alert" className="rounded-lg bg-red-50 p-2.5 text-xs text-red-700">{error}</div>}
        <div ref={messagesEndRef} />
        </div>
      </div>
      <ConversationScrollButton aria-label="Jump to latest" title="Jump to latest" className="h-10 w-10 bg-white shadow-sm"/>
      </>}
      </Conversation>
      <div className="chat-composer-area">
        {confirmClear && <div className="mb-3 rounded-md border border-line bg-paper p-3 text-sm"><p>Clear this brainstorm history? Saved outputs will stay in your library.</p><div className="mt-2 flex gap-3"><button className="min-h-11 text-red-700" disabled={clearing || streaming} onClick={clearBrainstorm}>{clearing ? "Clearing…" : "Clear brainstorm"}</button><button className="min-h-11" disabled={clearing} onClick={() => setConfirmClear(false)}>Keep conversation</button></div></div>}
        <input ref={fileInputRef} type="file" accept=".pdf,image/png,image/jpeg,image/webp,image/gif,text/plain" onChange={handleFileUpload} className="hidden" />
        <input ref={imageInputRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif" onChange={handleImageUpload} className="hidden" />
        <PromptInput onSubmit={() => { if (!streaming) void send(); }} onDrop={handleDrop} onDragOver={handleDragOver}>
          <UploadPreview uploads={uploads} onRemove={removeUpload} disabled={streaming}/>
          <PromptInputTextarea ref={textareaRef} aria-label="Brainstorm message" value={message} onChange={e => setMessage(e.target.value)} disabled={streaming} onPaste={handlePaste} placeholder={uploads.length ? "What should I look for in these files?" : "Explore an idea…"}/>
          <PromptInputFooter><PromptInputTools>
            <PromptInputButton aria-label="Attach a file" onClick={() => fileInputRef.current?.click()} disabled={parsing || processingUpload || streaming}><Paperclip size={15}/><span className="hidden sm:inline">Attach</span></PromptInputButton>
            <PromptInputButton aria-label="Attach an image" onClick={() => imageInputRef.current?.click()} disabled={processingUpload || streaming}><ImageIcon size={15}/><span className="hidden sm:inline">Image</span></PromptInputButton>
            {messages.length > 0 && !streaming && <><PromptInputButton aria-label={saving ? "Saving…" : saved ? "Saved" : "Save as context"} onClick={saveAsContext} disabled={saving || !fullConversation.trim()}><Save size={15}/><span className="sm:hidden">{saving ? "Saving…" : saved ? "Saved" : "Save"}</span><span className="hidden sm:inline">{saving ? "Saving…" : saved ? "Saved" : "Save as context"}</span></PromptInputButton><PromptInputButton aria-label="Clear" onClick={() => setConfirmClear(true)} disabled={clearing}><Trash2 size={15}/></PromptInputButton></>}
            {(processingUpload || parsing) && <span role="status" className="text-xs text-muted">Processing…</span>}
          </PromptInputTools><PromptInputSubmit streaming={streaming} onStop={cancelStream} disabled={clearing || processingUpload || parsing || (!message.trim() && uploads.length === 0)}/></PromptInputFooter>
        </PromptInput>
      </div>
    </section>
  );
}
