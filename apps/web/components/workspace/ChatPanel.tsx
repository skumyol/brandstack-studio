"use client";
import { useEffect, useLayoutEffect, useRef, useState, useCallback } from "react";
import { responseError, api, ChatMessageOut, ChatThread, ModelInfo, getHermesStatus, classifyIntent } from "@/lib/api";
import { Image as ImageIcon, Paperclip, Send, Square, Save, Plus, Trash2, MessageSquare, X, RotateCcw, Sparkles } from "lucide-react";
import { UploadedFile, validateFile, processFile } from "@/lib/upload";
import { UploadPreview, DropZoneOverlay } from "./UploadPreview";
import { MarkdownText } from "./MarkdownText";
import { ModelPicker } from "./ModelPicker";
import { AIConnectionNotice, useAIConnection } from "./AIConnectionNotice";

const agents = [
  { id: "brand_strategist", label: "Brand Strategist", desc: "Positioning, architecture, strategy" },
  { id: "hospitality_specialist", label: "Hospitality Specialist", desc: "Guest journey, operations, F&B" },
  { id: "naming_director", label: "Naming Director", desc: "Name routes, taglines, bilingual" },
  { id: "verbal_identity_writer", label: "Verbal Identity Writer", desc: "Refined copy, tone, client-ready text" },
  { id: "experience_designer", label: "Experience Designer", desc: "Spatial, sensory, service design" },
  { id: "client_partner", label: "Client Partner", desc: "Frame work for client approval" },
  { id: "project_manager", label: "Project Manager", desc: "Scope, timeline, actions, decisions" },
  { id: "red_team_critic", label: "Red Team Critic", desc: "Challenge weak logic, cliches, risks" },
  { id: "hermes", label: "Generalist (Hermes)", desc: "All-round brand agent that can use skills and tools" },
  { id: "auto", label: "Auto: pick for me", desc: "Reads your message and chooses the best-suited agent" },
];

const STEP_AGENT_MAP: Record<string, string> = {
  intake: "brand_strategist",
  context_analysis: "brand_strategist",
  audience: "brand_strategist",
  brand_opportunity: "brand_strategist",
  positioning: "brand_strategist",
  brand_story: "verbal_identity_writer",
  pillars: "brand_strategist",
  naming: "naming_director",
  experience_blueprint: "experience_designer",
  design_sensory_cues: "experience_designer",
  visual_identity_brief: "brand_strategist",
  deck_outline: "client_partner",
  critique: "red_team_critic",
  client_review: "client_partner",
  client_email: "client_partner",
  final_handover: "project_manager",
};

interface Message {
  role: string;
  content: string;
  streaming?: boolean;
  preview?: boolean;
  metadata?: {
    provider?: string;
    model?: string;
    agent?: string;
    validation?: { valid: boolean; errors: string[]; warnings: string[]; missing_sections: string[] };
    critique?: { scores: Record<string, string>; critique: string; status?: "complete" | "timed_out" | "invalid" | "failed" };
    regenerating?: boolean;
    regeneration_failed?: string;
    firstDraft?: string;
    status?: string;
    tool_calls?: { tool: string; args: Record<string, any>; status: "running" | "done"; result?: string }[];
  };
}

export function ChatPanel({ projectId, activeStep, onSaveOutput }: { projectId: number; activeStep: string; onSaveOutput: (content: string) => Promise<void> }) {
  const connection = useAIConnection();
  const [provider, setProvider] = useState("auto");
  const [model, setModel] = useState("auto");
  const [agent, setAgent] = useState("brand_strategist");
  const [availableModels, setAvailableModels] = useState<ModelInfo[]>([]);
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [savingIdx, setSavingIdx] = useState<number | null>(null);
  const [savedIdx, setSavedIdx] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [resumable, setResumable] = useState<string | null>(null);
  const [lastFailedMessage, setLastFailedMessage] = useState<string | null>(null);
  const [guidance, setGuidance] = useState<{ step_key: string; label: string; suggestion: string; suggestions?: string[]; tips?: string[]; context?: { has_brief: boolean; outputs_for_step: number; chats_for_step: number; next_step: { step_key: string; label: string } | null } } | null>(null);
  const [showSearch, setShowSearch] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<{ project_name: string; project_id: number; output_type: string; title: string; excerpt: string; score: number }[]>([]);
  const [searching, setSearching] = useState(false);
  const [uploads, setUploads] = useState<UploadedFile[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const [processingUpload, setProcessingUpload] = useState(false);
  const [threads, setThreads] = useState<ChatThread[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<number | null>(null);
  const [showThreadList, setShowThreadList] = useState(false);
  const [confirmAction, setConfirmAction] = useState<{ type: "clear" | "delete"; threadId?: number } | null>(null);
  const [hasMoreMessages, setHasMoreMessages] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [earlierError, setEarlierError] = useState("");
  const loadingMoreRef = useRef(false);
  const [hermesEnabled, setHermesEnabled] = useState(false);
  const [classifying, setClassifying] = useState(false);
  const [threadBusy, setThreadBusy] = useState(false);
  const threadOperation = useRef(false);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState("");
  const [historyRevision, setHistoryRevision] = useState(0);
  const contextRef = useRef("");
  contextRef.current = `${projectId}:${activeStep}`;
  const sendRevision = useRef(0);
  const selectedThread = useRef(activeThreadId);
  selectedThread.current = activeThreadId;
  const MESSAGE_PAGE_SIZE = 50;
  const sendingRef = useRef(false);
  const shouldScroll = useRef(true);
  const prependScroll = useRef<{ height: number; top: number } | null>(null);
  const scrollBox = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<(() => void) | null>(null);
  const receivedChunksRef = useRef(0);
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
    getHermesStatus()
      .then(s => setHermesEnabled(s.enabled))
      .catch(() => {});
  }, []);

  useEffect(() => {
    let cancelled = false;
    cancelStream();
    setMessages([]);
    setThreads([]);
    setActiveThreadId(null);
    setHasMoreMessages(false);
    loadingMoreRef.current = false; setLoadingMore(false); setEarlierError("");
    setHistoryError("");
    setHistoryLoading(true);
    setError(null);
    setLastFailedMessage(null);
    setConfirmAction(null);
    api<ChatThread[]>(`/projects/${projectId}/chat/threads?workflow_step=${activeStep}`)
      .then(ts => {
        if (cancelled) return;
        setThreads(ts);
        setActiveThreadId(ts[0]?.id ?? null);
        if (!ts.length) setHistoryLoading(false);
      })
      .catch(err => {
        if (cancelled) return;
        setHistoryError(err.message || "Could not load conversations.");
        setHistoryLoading(false);
      });
    return () => { cancelled = true; sendRevision.current++; abortRef.current?.(); };
  }, [projectId, activeStep, historyRevision]);

  useEffect(() => {
    if (activeThreadId === null || sendingRef.current) return;
    let cancelled = false;
    const context = `${projectId}:${activeStep}`;
    shouldScroll.current = true;
    loadingMoreRef.current = false; setLoadingMore(false); setEarlierError("");
    setHistoryLoading(true);
    setMessages([]);
    api<ChatMessageOut[]>(`/projects/${projectId}/chat/messages?thread_id=${activeThreadId}&limit=${MESSAGE_PAGE_SIZE}`)
      .then(msgs => {
        if (cancelled || contextRef.current !== context) return;
        setMessages(msgs.map(m => ({ role: m.role, content: m.content, preview: m.provider === "mock", metadata: { provider: m.provider, model: m.model, agent: m.agent } })));
        setHasMoreMessages(msgs.length === MESSAGE_PAGE_SIZE);
      })
      .catch(err => { if (!cancelled && contextRef.current === context) setHistoryError(err.message || "Could not load conversation history."); })
      .finally(() => { if (!cancelled && contextRef.current === context) setHistoryLoading(false); });
    return () => { cancelled = true; };
  }, [projectId, activeStep, activeThreadId]);

  async function loadMoreMessages() {
    if (activeThreadId === null || loadingMoreRef.current) return;
    const context = contextRef.current;
    const thread = activeThreadId;
    loadingMoreRef.current = true; setLoadingMore(true); setEarlierError("");
    try {
      const more = await api<ChatMessageOut[]>(`/projects/${projectId}/chat/messages?thread_id=${activeThreadId}&limit=${MESSAGE_PAGE_SIZE}&offset=${messages.length}`);
      if (contextRef.current !== context || selectedThread.current !== thread) return;
      if (more.length > 0) {
        const box = scrollBox.current;
        prependScroll.current = box ? { height: box.scrollHeight, top: box.scrollTop } : null;
        shouldScroll.current = false;
        setMessages(prev => [
          ...more.map(m => ({ role: m.role, content: m.content, preview: m.provider === "mock", metadata: { provider: m.provider, model: m.model, agent: m.agent } })),
          ...prev,
        ]);
        setHasMoreMessages(more.length === MESSAGE_PAGE_SIZE);
      } else setHasMoreMessages(false);
    } catch (reason) {
      if (contextRef.current === context && selectedThread.current === thread) setEarlierError(reason instanceof Error ? reason.message : "Could not load earlier messages. Try again.");
    } finally {
      if (contextRef.current === context && selectedThread.current === thread) { loadingMoreRef.current = false; setLoadingMore(false); }
    }
  }

  async function newChat() {
    if (threadOperation.current || streaming || historyLoading) return;
    const context = contextRef.current;
    threadOperation.current = true;
    setThreadBusy(true);
    try {
      const t = await api<ChatThread>(`/projects/${projectId}/chat/threads`, { method: "POST", body: JSON.stringify({ workflow_step: activeStep, title: "New Chat" }) });
      if (contextRef.current !== context) return;
      setThreads(prev => [t, ...prev]);
      setActiveThreadId(t.id);
      setMessages([]);
      setShowThreadList(false);
    } catch (err: any) {
      if (contextRef.current === context) setError(err.message || "Failed to create new chat");
    } finally { threadOperation.current = false; setThreadBusy(false); }
  }

  async function clearChat() {
    if (!activeThreadId) return;
    setConfirmAction({ type: "clear", threadId: activeThreadId });
  }

  async function deleteThread(threadId: number) {
    setConfirmAction({ type: "delete", threadId });
  }

  async function executeConfirm() {
    if (!confirmAction || threadOperation.current || streaming) return;
    const context = contextRef.current;
    threadOperation.current = true;
    setThreadBusy(true);
    const { type, threadId } = confirmAction;
    setConfirmAction(null);
    try {
      if (type === "clear" && threadId) {
        await api(`/projects/${projectId}/chat/threads/${threadId}/messages`, { method: "DELETE" });
        if (contextRef.current !== context) return;
        setMessages([]);
        setThreads(prev => prev.map(t => t.id === threadId ? { ...t, message_count: 0 } : t));
      } else if (type === "delete" && threadId) {
        await api(`/projects/${projectId}/chat/threads/${threadId}`, { method: "DELETE" });
        if (contextRef.current !== context) return;
        const remaining = threads.filter(t => t.id !== threadId);
        setThreads(remaining);
        if (activeThreadId === threadId) {
          if (remaining.length > 0) {
            setActiveThreadId(remaining[0].id);
          } else {
            const t = await api<ChatThread>(`/projects/${projectId}/chat/threads`, { method: "POST", body: JSON.stringify({ workflow_step: activeStep, title: "New Chat" }) });
            if (contextRef.current !== context) return;
            setThreads([t]);
            setActiveThreadId(t.id);
          }
        }
      }
    } catch (err: any) {
      if (contextRef.current === context) setError(err.message || `Failed to ${type} chat`);
    } finally { threadOperation.current = false; setThreadBusy(false); }
  }

  function selectThread(threadId: number) {
    if (streaming || threadBusy) return;
    setActiveThreadId(threadId);
    setShowThreadList(false);
  }

  useEffect(() => {
    let cancelled = false;
    api<{ step_key: string; label: string; suggestion: string; suggestions?: string[]; tips?: string[]; context?: { has_brief: boolean; outputs_for_step: number; chats_for_step: number; next_step: { step_key: string; label: string } | null } }>(`/projects/${projectId}/next-step?step=${encodeURIComponent(activeStep)}`)
      .then(value => { if (!cancelled) setGuidance(value); })
      .catch(() => { if (!cancelled) setGuidance(null); });
    return () => { cancelled = true; };
  }, [projectId, activeStep]);

  useEffect(() => {
    const recommended = STEP_AGENT_MAP[activeStep];
    if (recommended) setAgent(recommended);
  }, [activeStep]);

  // Auto-scroll to bottom when streaming or preserve position when prepending history
  useLayoutEffect(() => {
    const box = scrollBox.current;
    if (!box || !messages.length) return;
    if (prependScroll.current) {
      const { height, top } = prependScroll.current;
      prependScroll.current = null;
      box.scrollTop = top + box.scrollHeight - height;
    } else if (shouldScroll.current) {
      box.scrollTop = box.scrollHeight;
    }
  }, [messages]);

  function cancelStream() {
    sendRevision.current++;
    sendingRef.current = false;
    setClassifying(false);
    if (abortRef.current) {
      abortRef.current();
      abortRef.current = null;
    }
    setStreaming(false);
    // Mark the streaming placeholder as done so it keeps partial content
    setMessages(prev => prev.map(m => m.streaming ? { ...m, streaming: false } : m));
  }

  async function send(retryMessage?: string) {
    if (sendingRef.current || loadingMoreRef.current || threadOperation.current || historyLoading || historyError || processingUpload) return;
    const context = contextRef.current;
    const revision = ++sendRevision.current;
    const isCurrent = () => contextRef.current === context && sendRevision.current === revision;
    sendingRef.current = true;
    shouldScroll.current = true;
    setStreaming(true);
    try {
    setError(null);
    setResumable(null);
    receivedChunksRef.current = 0;
    setLastFailedMessage(null);

    // Intent classification: if agent is "auto", classify before sending
    let effectiveAgent = agent;
    let effectiveStep = activeStep;
    if (agent === "auto" && retryMessage === undefined) {
      const userMsg = message || (uploads.length > 0 ? "Please analyze the attached files." : "");
      if (userMsg) {
        setClassifying(true);
        try {
          const result = await classifyIntent(userMsg, activeStep);
          if (!isCurrent()) return;
          effectiveAgent = result.agent;
          effectiveStep = result.workflow_step;
        } catch {
          // Fallback to current step's default
          effectiveAgent = STEP_AGENT_MAP[activeStep] || "brand_strategist";
        } finally {
          if (isCurrent()) setClassifying(false);
        }
      } else {
        setStreaming(false);
        return;
      }
    }

    if (!isCurrent()) return;
    // Ensure we have an active thread before sending
    let threadId = activeThreadId;
    if (threadId === null) {
      try {
        const t = await api<ChatThread>(`/projects/${projectId}/chat/threads`, {
          method: "POST",
          body: JSON.stringify({ workflow_step: activeStep, title: "New Chat" }),
        });
        if (!isCurrent()) return;
        setThreads(prev => [t, ...prev]);
        setActiveThreadId(t.id);
        threadId = t.id;
      } catch {
        if (!isCurrent()) return;
        setError("Failed to create chat thread");
        setStreaming(false);
        return;
      }
    }

    setStreaming(true);
    const userMsg = retryMessage !== undefined
      ? retryMessage
      : (message || (uploads.length > 0 ? "Please analyze the attached files." : ""));
    if (!userMsg && uploads.length === 0) { setStreaming(false); return; }

    const displayMsg = uploads.length > 0 && retryMessage === undefined
      ? `${userMsg}\n[Attachments: ${uploads.map(u => u.name).join(", ")}]`
      : userMsg;
    setMessages(prev => [...prev, { role: "user", content: displayMsg }]);
    setMessage("");

    // Add placeholder for assistant response
    setMessages(prev => [...prev, { role: "assistant", content: "", streaming: true, preview: provider === "mock" || connection.state === "preview" && provider === "auto" }]);

    const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "/api";
    const useMultimodal = uploads.length > 0;
    const url = useMultimodal
      ? `${API_BASE}/projects/${projectId}/chat/multimodal/stream`
      : `${API_BASE}/projects/${projectId}/chat/stream`;

    // Use fetch with SSE for streaming
    try {
      const body = useMultimodal
        ? JSON.stringify({
            message: userMsg,
            provider,
            model,
            agent: effectiveAgent,
            workflow_step: effectiveStep,
            thread_id: threadId || 0,
            attachments: uploads.map(u => ({ type: u.type, mime_type: u.mime_type, data: u.data })),
          })
        : JSON.stringify({
            message: displayMsg,
            provider,
            model,
            agent: effectiveAgent,
            workflow_step: effectiveStep,
            thread_id: threadId || 0,
          });

      const abortController = new AbortController();
      abortRef.current = () => abortController.abort();
      const response = await fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        credentials: "include",
        body,
        signal: abortController.signal,
      });

      if (!isCurrent()) return;
      if (!response.ok) {
        throw await responseError(response);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error("No response body");

      const decoder = new TextDecoder();
      let buffer = "";
      let currentEvent = "";
      let streamDone = false;
      let streamFailed = false;

      abortRef.current = () => {
        abortController.abort();
        reader.cancel();
      };

      while (true) {
        const { done, value } = await reader.read();
        if (!isCurrent()) return;
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.trim()) {
            currentEvent = "";
            continue;
          }

          // Parse SSE format
          if (line.startsWith("event: ")) {
            currentEvent = line.slice(7).trim();
            continue;
          }
          if (line.startsWith("data: ")) {
            const data = line.slice(6);
            try {
              const parsed = JSON.parse(data);

              if (currentEvent === "chunk" && parsed.text) {
                receivedChunksRef.current += 1;
                // Chunk event
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    return [
                      ...prev.slice(0, -1),
                      { ...last, content: last.content + parsed.text, streaming: true, metadata: last.metadata?.status ? { ...last.metadata, status: undefined } : last.metadata }
                    ];
                  }
                  return prev;
                });
              } else if (currentEvent === "done" && parsed.full_response !== undefined) {
                streamDone = true;
                // Commit the submitted attachments only after completion.
                setUploads(prev => prev.filter(item => !uploads.includes(item)));
                // Done event
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    return [
                      ...prev.slice(0, -1),
                      { ...last, content: parsed.full_response, streaming: false }
                    ];
                  }
                  return prev;
                });
                // Update thread message_count locally
                setThreads(prev => prev.map(t =>
                  t.id === threadId
                    ? { ...t, message_count: t.message_count + 2 }
                    : t
                ));
                // Auto-title: if thread is still "New Chat", update from first message
                const currentThread = threads.find(t => t.id === threadId);
                if (currentThread && (currentThread.title === "New Chat" || !currentThread.title)) {
                  const autoTitle = displayMsg.slice(0, 50).trim() + (displayMsg.length > 50 ? "..." : "");
                  api(`/projects/${projectId}/chat/threads/${threadId}`, {
                    method: "PATCH",
                    body: JSON.stringify({ title: autoTitle }),
                  }).then(() => {
                    setThreads(prev => prev.map(t =>
                      t.id === threadId ? { ...t, title: autoTitle } : t
                    ));
                  }).catch(() => {});
                }
                // Notify BriefEditor if brief was auto-updated
                if (parsed.brief_updated) {
                  window.dispatchEvent(new Event("brief_updated"));
                }
              } else if (currentEvent === "error" && parsed.error) {
                streamFailed = true;
                setError(parsed.error);
                setMessage(userMsg);
                setResumable(null);
                setLastFailedMessage(uploads.length ? null : userMsg);
                setMessages(prev => prev.filter(m => !m.streaming || m.content.trim()).map(m => m.streaming ? { ...m, streaming: false } : m));
              } else if (currentEvent === "validation") {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    return [
                      ...prev.slice(0, -1),
                      { ...last, metadata: { ...last.metadata, validation: parsed } }
                    ];
                  }
                  return prev;
                });
              } else if (currentEvent === "critique") {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    return [
                      ...prev.slice(0, -1),
                      { ...last, metadata: { ...last.metadata, critique: parsed } }
                    ];
                  }
                  return prev;
                });
              } else if (currentEvent === "regenerate") {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    return [
                      ...prev.slice(0, -1),
                      { ...last, content: "", streaming: true, metadata: { ...last.metadata, regenerating: true, firstDraft: last.content } }
                    ];
                  }
                  return prev;
                });
              } else if (currentEvent === "regenerate_failed") {
                setMessages(prev => prev.map((item, index) => index === prev.length - 1 && item.role === "assistant"
                  ? { ...item, metadata: { ...item.metadata, regenerating: false, regeneration_failed: parsed.message } }
                  : item));
              } else if (currentEvent === "status" && parsed.message) {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    return [...prev.slice(0, -1), { ...last, metadata: { ...last.metadata, status: parsed.message } }];
                  }
                  return prev;
                });
              } else if (currentEvent === "tool_call") {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    const toolCalls = [...(last.metadata?.tool_calls || []), { tool: parsed.tool, args: parsed.args, status: "running" as const }];
                    return [
                      ...prev.slice(0, -1),
                      { ...last, metadata: { ...last.metadata, tool_calls: toolCalls } }
                    ];
                  }
                  return prev;
                });
              } else if (currentEvent === "tool_result") {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    const toolCalls = [...(last.metadata?.tool_calls || [])];
                    const idx = toolCalls.findIndex(tc => tc.tool === parsed.tool && tc.status === "running");
                    if (idx >= 0) {
                      toolCalls[idx] = { ...toolCalls[idx], status: "done" as const, result: parsed.result };
                    }
                    return [
                      ...prev.slice(0, -1),
                      { ...last, metadata: { ...last.metadata, tool_calls: toolCalls } }
                    ];
                  }
                  return prev;
                });
              } else if (currentEvent === "metadata") {
                // Metadata event - can store if needed
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  if (last?.role === "assistant") {
                    return [
                      ...prev.slice(0, -1),
                      { ...last, preview: parsed.provider === "mock", metadata: { ...last.metadata, ...parsed } }
                    ];
                  }
                  return prev;
                });
              }
            } catch (e) {
              // Ignore parse errors
            }
          }
        }
      }
      if (!streamDone && !streamFailed && isCurrent() && receivedChunksRef.current > 0) {
        // Stream ended without a done event — treat as a dropped stream and offer resume.
        setResumable(String(threadId));
        setError("The response was cut off before it finished.");
      }
    } catch (err: any) {
      if (!isCurrent()) return;
      if (err.name === "AbortError") {
        // User clicked Stop — keep partial content, no error
        setMessages(prev => prev.map(m => m.streaming ? { ...m, streaming: false } : m));
      } else if (receivedChunksRef.current > 0) {
        // Stream dropped mid-response — keep the partial reply and offer resume.
        setResumable(String(threadId));
        setError("The response was cut off before it finished.");
        setMessages(prev => prev.map(m => m.streaming ? { ...m, streaming: false } : m));
      } else {
        setError(err.message || "Failed to stream response");
        setMessage(userMsg);
        setLastFailedMessage(uploads.length ? null : userMsg);
        // Rollback: remove both the user message and the streaming placeholder
        setMessages(prev => {
          const filtered = prev.filter(m => !m.streaming);
          // Remove the last user message if it matches what we just sent
          const lastIdx = filtered.length - 1;
          if (lastIdx >= 0 && filtered[lastIdx].role === "user" && filtered[lastIdx].content === displayMsg) {
            return filtered.slice(0, lastIdx);
          }
          return filtered;
        });
      }
    } finally {
      if (isCurrent()) {
        setMessages(prev => prev.map(m => m.streaming ? { ...m, streaming: false } : m));
        setStreaming(false);
        abortRef.current = null;
      }
    }
    } finally { if (isCurrent()) { sendingRef.current = false; setStreaming(false); } }
  }

  async function saveMessage(content: string, idx: number) {
    setSavingIdx(idx);
    setSavedIdx(null);
    try {
      await onSaveOutput(content);
      setSavedIdx(idx);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the output. Try again.");
    } finally {
      setSavingIdx(null);
    }
  }

  function applySuggestion(text: string) {
    setMessage(text);
    requestAnimationFrame(() => {
      const ta = textareaRef.current;
      if (!ta) return;
      ta.focus();
      ta.setSelectionRange(text.length, text.length);
      autoResize();
    });
  }

  async function resumeStream() {
    const threadId = resumable;
    if (!threadId || streaming) return;
    const originalRequest = [...messages].reverse().find(item => item.role === "user")?.content;
    const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "/api";
    setStreaming(true);
    setError("");
    const generation = ++sendRevision.current;
    const isCurrent = () => generation === sendRevision.current;
    const abortController = new AbortController();
    abortRef.current = () => abortController.abort();
    try {
      const response = await fetch(`${API_BASE}/projects/${projectId}/chat/stream/resume?thread_id=${encodeURIComponent(threadId)}`, { credentials: "include", signal: abortController.signal });
      if (!isCurrent()) return;
      if (!response.ok) throw await responseError(response);
      const reader = response.body?.getReader();
      if (!reader) throw new Error("No response body");
      abortRef.current = () => { abortController.abort(); reader.cancel(); };
      const decoder = new TextDecoder();
      let buffer = "";
      let currentEvent = "";
      setMessages(prev => {
        const last = prev[prev.length - 1];
        return last?.role === "assistant" ? [...prev.slice(0, -1), { ...last, streaming: true }] : [...prev, { role: "assistant" as const, content: "", streaming: true }];
      });
      while (true) {
        const { done, value } = await reader.read();
        if (!isCurrent()) return;
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        for (const line of lines) {
          if (!line.trim()) { currentEvent = ""; continue; }
          if (line.startsWith("event: ")) { currentEvent = line.slice(7).trim(); continue; }
          if (line.startsWith("data: ")) {
            try {
              const parsed = JSON.parse(line.slice(6));
              if (currentEvent === "chunk" && parsed.text) {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  return last?.role === "assistant" ? [...prev.slice(0, -1), { ...last, content: last.content + parsed.text, streaming: true }] : prev;
                });
              } else if (currentEvent === "done" && parsed.full_response !== undefined) {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  return last?.role === "assistant" ? [...prev.slice(0, -1), { ...last, content: parsed.full_response, streaming: false }] : prev;
                });
                setResumable(null);
                if (parsed.brief_updated) window.dispatchEvent(new Event("brief_updated"));
              } else if (currentEvent === "error" && parsed.error) {
                setError(parsed.error);
                setResumable(null);
                setLastFailedMessage(originalRequest || null);
                if (originalRequest) setMessage(prev => prev || originalRequest);
                setMessages(prev => prev.filter(m => !(m.streaming && !m.content)).map(m => m.streaming ? { ...m, streaming: false } : m));
              } else if (currentEvent === "validation" || currentEvent === "critique") {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  return last?.role === "assistant" ? [...prev.slice(0, -1), { ...last, metadata: { ...last.metadata, [currentEvent]: parsed } }] : prev;
                });
              } else if (currentEvent === "regenerate") {
                setMessages(prev => {
                  const last = prev[prev.length - 1];
                  return last?.role === "assistant" ? [...prev.slice(0, -1), { ...last, content: "", streaming: true, metadata: { ...last.metadata, regenerating: true } }] : prev;
                });
              } else if (currentEvent === "regenerate_failed") {
                setMessages(prev => prev.map((item, index) => index === prev.length - 1 && item.role === "assistant"
                  ? { ...item, metadata: { ...item.metadata, regenerating: false, regeneration_failed: parsed.message } }
                  : item));
              }
            } catch (e) { /* ignore parse errors */ }
          }
        }
      }
    } catch (err: any) {
      if (!isCurrent()) return;
      if (err.name !== "AbortError") setError(err.message || "Could not resume the response. Please try again.");
      setMessages(prev => prev.map(m => m.streaming ? { ...m, streaming: false } : m));
    } finally {
      if (isCurrent()) {
        setMessages(prev => prev.map(m => m.streaming ? { ...m, streaming: false } : m));
        setStreaming(false);
        abortRef.current = null;
      }
    }
  }

  const addFiles = useCallback(async (files: FileList | File[]) => {
    const fileArr = Array.from(files);
    for (const file of fileArr) {
      const err = validateFile(file);
      if (err) { setError(err); continue; }
      setError(null);
      setProcessingUpload(true);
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

  async function runSearch() {
    if (!searchQuery.trim()) return;
    setSearching(true);
    try {
      const res = await api<{ query: string; results: typeof searchResults }>(`/projects/search-context?q=${encodeURIComponent(searchQuery)}`);
      setSearchResults(res.results);
    } catch (err: any) {
      setError(err.message || "Search failed");
    } finally {
      setSearching(false);
    }
  }

  const stepLabel = guidance?.step_key === activeStep && guidance.label ? guidance.label : activeStep.replace(/_/g, " ");
  const followUps = [
    { label: "Full deliverable", prompt: `Produce the full ${stepLabel} deliverable in the step format, using the brief, saved outputs, and everything we've discussed.` },
    { label: "Sharpen", prompt: "Make this sharper and more specific to this project: cut generic language, add concrete project truths, and keep the same structure." },
    { label: "Red-team it", prompt: "Red-team this: what would a skeptical client or operator challenge first? Be specific, then suggest fixes." },
    { label: "Client-ready short version", prompt: "Give me a client-ready short version of this, under 120 words." },
  ];

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div className="shrink-0 border-b border-line bg-white px-4 py-3">
        <div className="workspace-toolbar">
          <span className="h-2 w-2 rounded-full bg-accent"></span>
          <ModelPicker
            provider={provider}
            model={model}
            models={availableModels}
            disabled={streaming || agent === "hermes"}
            title={agent === "hermes" ? "Hermes manages its own provider" : "Model selection. Auto picks the best model for each workflow step"}
            onChange={(p, m) => { setProvider(p); setModel(m); }}
          />
          <div className="ml-auto flex min-w-0 items-center gap-1.5">
            {(() => { const a = agents.find(x => x.id === agent); return a ? <span className="hidden truncate whitespace-nowrap text-xs text-muted xl:inline">{a.desc}</span> : null; })()}
            <select aria-label="Agent" className="input max-w-[11rem] px-2 py-0.5 text-xs sm:max-w-none" value={agent} onChange={e => setAgent(e.target.value)} disabled={streaming || classifying} title={agents.find(x => x.id === agent)?.desc || "Each agent persona has different expertise"}>
              {agents.filter(a => a.id !== "hermes" || hermesEnabled).map(a => <option key={a.id} value={a.id}>{a.id === STEP_AGENT_MAP[activeStep] ? `${a.label} (recommended)` : a.label}</option>)}
            </select>
            {classifying && <span className="text-xs text-accent animate-pulse">Choosing an agent…</span>}
          </div>
        </div>
        <div className="mt-1 flex items-center gap-1.5">
          <button
            className="flex items-center gap-1 rounded-full border border-line bg-white/60 px-2 py-0.5 text-xs text-muted hover:text-ink hover:bg-white transition"
            onClick={() => setShowThreadList(!showThreadList)}
            disabled={streaming}
          >
            <MessageSquare className="h-3 w-3" />
            {threads.length > 1 ? `${threads.length} chats` : "1 chat"}
          </button>
          <button
            className="flex items-center gap-1 rounded-full border border-line bg-white/60 px-2 py-0.5 text-xs text-muted hover:text-ink hover:bg-white transition"
            onClick={newChat}
            disabled={streaming || threadBusy || historyLoading}
            title="Start a new conversation. Old chat is preserved"
          >
            <Plus className="h-3 w-3" /> New
          </button>
          {activeThreadId != null && (
            <button
              className="flex items-center gap-1 rounded-full border border-line bg-white/60 px-2 py-0.5 text-xs text-muted hover:text-red-600 hover:bg-white transition"
              onClick={clearChat}
              disabled={streaming || threadBusy || historyLoading || messages.length === 0}
              title="Delete all messages in this chat"
            >
              <Trash2 className="h-3 w-3" /> Clear
            </button>
          )}
          <button className="ml-auto text-xs text-muted hover:text-ink" onClick={() => setShowSearch(!showSearch)} disabled={streaming} aria-expanded={showSearch}>Search projects</button>
        </div>
      </div>
      {showThreadList && threads.length > 0 && (
        <div className="shrink-0 border-b border-line bg-stonepanel/30 p-2 space-y-0.5">
          <div className="flex items-center justify-between mb-1">
            <span className="text-xs font-medium text-muted uppercase tracking-wider">Chat history</span>
            <button aria-label="Close chat history" className="min-h-11 min-w-11 text-muted hover:text-ink" onClick={() => setShowThreadList(false)}><X className="h-3 w-3" /></button>
          </div>
          {threads.map(t => (
            <div
              key={t.id}
              className={`flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs cursor-pointer transition ${activeThreadId === t.id ? "bg-ink text-paper" : "hover:bg-white/70 text-muted hover:text-ink"}`}
            >
              <button className="flex min-h-11 min-w-0 flex-1 items-center gap-2 text-left" onClick={() => selectThread(t.id)} disabled={streaming || threadBusy} aria-pressed={activeThreadId === t.id}>
                <MessageSquare className="h-3 w-3 shrink-0" />
                <span className="min-w-0 flex-1 truncate">{t.title || `Chat ${t.id}`}</span>
                <span className={`text-xs ${activeThreadId === t.id ? "text-paper/60" : "text-muted"}`}>{t.message_count} msg</span>
              </button>
              <button
                className={`shrink-0 rounded p-0.5 hover:bg-white/20 ${activeThreadId === t.id ? "text-paper/60" : "text-muted hover:text-red-600"}`}
                onClick={(e) => { e.stopPropagation(); deleteThread(t.id); }}
                title="Delete this chat" aria-label={`Delete ${t.title || `Chat ${t.id}`}`} disabled={streaming || threadBusy}
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      )}
      {confirmAction && (
        <div className="shrink-0 border-b border-red-200 bg-red-50/60 p-2.5">
          <div className="flex items-center gap-2">
            <span className="text-xs text-red-700">
              {confirmAction.type === "delete"
                ? "Delete this chat and all its messages? This cannot be undone."
                : "Clear all messages in this chat? This cannot be undone."}
            </span>
            <button
              className="ml-auto rounded-full bg-red-600 px-2.5 py-1 text-xs text-white hover:bg-red-700 transition"
              onClick={executeConfirm}
            >
              {confirmAction.type === "delete" ? "Delete" : "Clear"}
            </button>
            <button
              className="rounded-full border border-line px-2.5 py-1 text-xs text-muted hover:text-ink"
              onClick={() => setConfirmAction(null)}
            >
              Cancel
            </button>
          </div>
        </div>
      )}
      {showSearch && (
        <div className="shrink-0 border-b border-line bg-stonepanel/30 p-2.5">
          <div className="flex gap-2">
            <input className="input flex-1 text-xs" value={searchQuery} onChange={e => setSearchQuery(e.target.value)} onKeyDown={e => { if (e.key === "Enter") runSearch(); }} placeholder="Search across all projects..." />
            <button className="studio-button text-xs px-2.5 py-1" onClick={runSearch} disabled={searching || !searchQuery.trim()}>{searching ? "..." : "Search"}</button>
          </div>
          {searchResults.length > 0 && (
            <div className="mt-2 max-h-[200px] space-y-1.5 overflow-y-auto">
              {searchResults.map((r, i) => (
                <div key={i} className="rounded-lg border border-line bg-white/60 p-2">
                  <div className="flex items-center gap-1.5 text-xs text-muted">
                    <span className="font-medium text-ink">{r.project_name}</span>
                    <span>·</span>
                    <span>{r.output_type.replace(/_/g, " ")}</span>
                  </div>
                  <div className="text-xs font-medium">{r.title}</div>
                  <p className="mt-0.5 line-clamp-2 text-xs text-muted">{r.excerpt}</p>
                </div>
              ))}
            </div>
          )}
          {searchResults.length === 0 && searchQuery && !searching && (
            <p className="mt-2 text-xs text-muted">No results found. Try different keywords.</p>
          )}
        </div>
      )}
      <AIConnectionNotice state={connection.state} onRetry={connection.retry} />
      <div
        ref={node => { dropZoneRef.current = node; scrollBox.current = node; }}
        onScroll={() => { const box = scrollBox.current; if (box) shouldScroll.current = box.scrollHeight - box.scrollTop - box.clientHeight < 100; }}
        style={{ overflowAnchor: "none" }}
        className="workspace-scroll relative min-h-0 flex-1 space-y-4 overflow-y-auto p-4 sm:p-6"
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onPaste={handlePaste}
      >
        <DropZoneOverlay visible={dragOver} />
        <UploadPreview uploads={uploads} onRemove={removeUpload} disabled={streaming} />
        {historyLoading && <p role="status" className="text-sm text-muted">Loading conversation…</p>}
        {historyError && <div role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-700">{historyError}<button className="ml-3 underline" onClick={() => setHistoryRevision(value => value+1)}>Retry history</button></div>}
        {earlierError && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-700">{earlierError}</p>}
        {hasMoreMessages && (
          <div className="flex justify-center py-2">
            <button
              className="rounded-full border border-line bg-white/60 px-3 py-1 text-xs text-muted hover:text-ink hover:bg-white transition"
              onClick={loadMoreMessages}
              disabled={streaming || loadingMore}
            >
              {loadingMore ? "Loading history…" : "Load earlier messages"}
            </button>
          </div>
        )}
        {messages.length === 0 && guidance && (
          <div className="studio-card border-line p-3">
            <div className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-accent"></span>
              <div className="text-sm font-medium">{guidance.label || activeStep.replace(/_/g, " ")}</div>
              {guidance.context && (
                <div className="ml-auto flex items-center gap-2 text-xs text-muted">
                  {!guidance.context.has_brief && <span className="rounded-full bg-amber-100 px-1.5 py-0.5 text-amber-700">No brief</span>}
                  {guidance.context.outputs_for_step > 0 && <span>{guidance.context.outputs_for_step} outputs</span>}
                  {guidance.context.chats_for_step > 0 && <span>{guidance.context.chats_for_step} chats</span>}
                </div>
              )}
            </div>
            {guidance.tips && guidance.tips.length > 0 && (
              <ul className="mt-2 space-y-0.5 text-xs text-muted">
                {guidance.tips.map((tip, i) => <li key={i}>{tip}</li>)}
              </ul>
            )}
            {guidance.suggestions && guidance.suggestions.length > 0 ? (
              <div className="mt-2 space-y-1.5">
                <p className="text-xs text-muted">Start with a prompt:</p>
                {guidance.suggestions.map((s, i) => (
                  <button
                    key={i}
                    className={`block w-full rounded-lg border px-2.5 py-1.5 text-left text-xs transition hover:bg-white hover:text-accent ${i === 0 ? "border-accent/30 bg-white text-ink" : "border-transparent bg-white/60 text-ink/80"}`}
                    onClick={() => applySuggestion(s)}
                    disabled={streaming}
                  >
                    {s}
                  </button>
                ))}
              </div>
            ) : guidance.suggestion ? (
              <>
                <p className="mt-1 text-xs text-muted">{guidance.suggestion}</p>
                <button className="mt-1.5 text-xs text-accent hover:underline" onClick={() => applySuggestion(guidance.suggestion)} disabled={streaming}>
                  Use suggestion →
                </button>
              </>
            ) : null}
            {guidance.context?.next_step && (
              <div className="mt-2 border-t border-line pt-2 text-xs text-muted">
                Next up: <span className="text-accent">{guidance.context.next_step.label}</span>
              </div>
            )}
          </div>
        )}
        {messages.map((m, idx) => (
          <div key={idx} className={`rounded-lg p-4 ${m.role === "user" ? "bg-stonepanel text-ink" : "bg-white"}`}>
            <div className="flex items-center gap-2 text-xs uppercase tracking-wider opacity-50">
              {m.role === "user" ? "You" : m.preview ? "Preview response" : (m.metadata?.agent?.replace(/_/g, " ") || "Assistant")}
              {m.streaming && <span className="inline-flex items-center gap-1"><span className="h-1 w-1 animate-pulse rounded-full bg-emerald-500"></span></span>}
            </div>
            {m.role === "assistant" && m.streaming && !m.content && !m.metadata?.regenerating && (
              <p role="status" className="mt-3 animate-pulse text-sm text-muted">
                {m.metadata?.tool_calls?.some(tc => tc.status === "running") ? "Looking things up…" : m.metadata?.status || "Reading the brief and saved outputs, then drafting…"}
              </p>
            )}
            {m.role === "assistant" && m.streaming && m.content && m.metadata?.status && !m.metadata?.regenerating && (
              <p role="status" className="mt-2 animate-pulse text-xs text-muted">{m.metadata.status}</p>
            )}
            {m.role === "assistant"
              ? <MarkdownText content={m.content} className="mt-3 text-sm" />
              : <pre className="mt-1 whitespace-pre-wrap font-sans text-sm leading-6">{m.content}</pre>
            }
            {m.role === "assistant" && m.metadata?.tool_calls && m.metadata.tool_calls.length > 0 && (
              <div className="mt-1.5 space-y-1">
                {m.metadata.tool_calls.map((tc, i) => (
                  <div key={i} className="flex items-center gap-1.5 rounded bg-stonepanel/60 px-2 py-1 text-xs text-muted">
                    <span className={`h-1.5 w-1.5 rounded-full ${tc.status === "running" ? "animate-pulse bg-amber-500" : "bg-emerald-500"}`} />
                    <span className="font-medium">{tc.tool.replace(/_/g, " ")}</span>
                    {tc.args && Object.keys(tc.args).length > 0 && (
                      <span className="opacity-60">({Object.entries(tc.args).map(([k, v]) => `${k}: ${String(v).slice(0, 40)}`).join(", ")})</span>
                    )}
                    {tc.status === "done" && tc.result && (
                      <span className="opacity-40 truncate max-w-[200px]">→ {tc.result.slice(0, 80)}</span>
                    )}
                  </div>
                ))}
              </div>
            )}
            {m.role === "assistant" && m.metadata?.regenerating && (
              <p className="mt-1.5 text-xs text-amber-700">{m.streaming ? "Self-critique found weak spots. Writing an improved version…" : "Improved after self-critique."}</p>
            )}
            {m.role === "assistant" && m.metadata?.regeneration_failed && (
              <p className="mt-2 text-xs text-amber-800" role="status">{m.metadata.regeneration_failed}</p>
            )}
            {m.role === "assistant" && m.metadata?.critique?.status && m.metadata.critique.status !== "complete" && (
              <p className="mt-2 text-xs text-amber-800" role="status">Automatic review incomplete. Review this draft before sharing it.</p>
            )}
            {m.role === "assistant" && m.metadata?.firstDraft && !m.streaming && (
              <details className="mt-1.5 text-xs"><summary className="cursor-pointer text-muted hover:text-ink">Show first draft</summary><div className="mt-1 rounded-md border border-line p-2"><MarkdownText content={m.metadata.firstDraft} className="text-xs" /></div></details>
            )}
            {m.role === "assistant" && m.metadata?.validation && (m.metadata.validation.errors.length > 0 || m.metadata.validation.warnings.length > 0 || m.metadata.validation.missing_sections.length > 0) && (
              <div className="mt-2 rounded-md border border-amber-200 bg-amber-50 p-2 text-xs text-amber-800">
                <span className="font-medium">Needs attention</span>
                <ul className="mt-1 list-disc space-y-0.5 pl-4">
                  {m.metadata.validation.errors.map((item, i) => <li key={`e${i}`}>{item}</li>)}
                  {m.metadata.validation.warnings.map((item, i) => <li key={`w${i}`}>{item}</li>)}
                  {m.metadata.validation.missing_sections.map((item, i) => <li key={`m${i}`}>Missing section: {item.replace(/_/g, " ")}</li>)}
                </ul>
              </div>
            )}
            {m.role === "assistant" && m.metadata?.critique && (
              <div className="mt-2">
                {Object.keys(m.metadata.critique.scores || {}).length > 0 && (
                  <div className="flex flex-wrap items-center gap-1">
                    {m.metadata.regenerating && <span className="mr-1 text-xs text-muted">First-draft scores:</span>}
                    {Object.entries(m.metadata.critique.scores).map(([key, val]) => (
                      <span key={key} className={`rounded-full px-1.5 py-0.5 text-xs uppercase tracking-wider ${String(val).toLowerCase() === "strong" ? "bg-emerald-100 text-emerald-700" : String(val).toLowerCase() === "medium" ? "bg-amber-100 text-amber-700" : "bg-red-100 text-red-700"}`}>{key.replace(/_/g, " ")}: {val}</span>
                    ))}
                  </div>
                )}
                {m.metadata.critique.critique && (
                  <details className="mt-1.5 text-xs"><summary className="cursor-pointer text-muted hover:text-ink">Self-critique notes</summary><pre className="mt-1 whitespace-pre-wrap font-sans leading-5 text-muted">{m.metadata.critique.critique}</pre></details>
                )}
              </div>
            )}
            {m.role === "assistant" && !m.streaming && m.content && (
              <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1">
                <button className="flex min-h-8 items-center gap-1 text-xs text-accent hover:underline" onClick={() => void saveMessage(m.content, idx)} disabled={savingIdx !== null || streaming}>
                  <Save className="h-3 w-3" aria-hidden="true" />
                  {savingIdx === idx ? "Saving…" : savedIdx === idx ? "Saved to outputs" : "Save as output"}
                </button>
                {idx === messages.length - 1 && !streaming && !m.preview && (
                  <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Follow-up actions">
                    {followUps.map(f => (
                      <button key={f.label} className="min-h-8 rounded-full border border-line px-2.5 py-0.5 text-xs text-muted transition hover:border-ink/30 hover:text-ink" onClick={() => void send(f.prompt)} disabled={loadingMore || threadBusy || historyLoading || processingUpload}>
                        {f.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
        {error && (
          <div role="alert" className="rounded-lg bg-red-50 p-2.5 text-xs text-red-700">
            <div className="flex items-center gap-2">
              <span className="flex-1">{error}</span>
              {resumable && !streaming && (
                <button
                  className="flex items-center gap-1 rounded-full bg-accent px-2.5 py-1 text-xs text-paper hover:opacity-90 transition"
                  onClick={() => void resumeStream()}
                >
                  <RotateCcw className="h-3 w-3" /> Resume
                </button>
              )}
              {lastFailedMessage && !streaming && (
                <button
                  className="flex items-center gap-1 rounded-full bg-red-600 px-2.5 py-1 text-xs text-white hover:bg-red-700 transition"
                  onClick={() => send(lastFailedMessage)}
                >
                  <RotateCcw className="h-3 w-3" /> Retry
                </button>
              )}
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>
      <div className="shrink-0 border-t border-line bg-white px-3 pb-3 pt-2 sm:p-4">
        <div className="mb-1.5 flex flex-wrap items-center gap-2 sm:mb-2">
          <input ref={fileInputRef} type="file" accept=".pdf,image/png,image/jpeg,image/webp,image/gif,text/plain" onChange={handleFileUpload} className="hidden" />
          <input ref={imageInputRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif" onChange={handleImageUpload} className="hidden" />
          <button className="flex items-center gap-1 text-xs text-muted hover:text-ink px-2.5 py-1" onClick={() => fileInputRef.current?.click()} disabled={streaming || processingUpload}>
            <Paperclip className="h-3.5 w-3.5" /> Attach
          </button>
          <button className="flex items-center gap-1 text-xs text-muted hover:text-ink px-2.5 py-1" onClick={() => imageInputRef.current?.click()} disabled={streaming || processingUpload}>
            <ImageIcon className="h-3.5 w-3.5" /> Image
          </button>
          {processingUpload && (
            <span className="text-xs text-muted animate-pulse">Processing upload...</span>
          )}
        </div>
        <div className="flex gap-2">
          <textarea ref={textareaRef} className="input min-h-[48px] max-h-[140px] resize-none py-2.5 text-sm sm:min-h-[64px] sm:py-3" aria-label="Chat message" value={message} onChange={e => { setMessage(e.target.value); autoResize(); }} disabled={streaming} onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} onPaste={handlePaste} placeholder={uploads.length > 0 ? "Describe what you want AI to analyze (or just press Send)…" : `Ask about ${stepLabel}, or ask for the full deliverable…`} />
          {streaming ? (
            <button className="studio-button self-end bg-red-600 hover:bg-red-700 px-3 py-1.5 text-xs flex items-center gap-1" onClick={cancelStream}>
              <Square className="h-3 w-3" /> Stop
            </button>
          ) : (
            <button className="studio-button self-end px-3 py-1.5 text-xs flex items-center gap-1" onClick={() => send()} disabled={loadingMore || threadBusy || historyLoading || !!historyError || processingUpload || (!message.trim() && uploads.length === 0)}>
              <Send className="h-3 w-3" /> Send
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
