"use client";
import { useEffect, useState } from "react";
import { api, OutputDocument, ChatMessageOut, ChatThread, WorkflowStep } from "@/lib/api";
import { MarkdownText } from "./MarkdownText";
import { Save, X, Edit3, MessageSquare, FileText, RotateCcw, ChevronDown, ChevronRight } from "lucide-react";

export function StepReview({ projectId, step, onReopen }: { projectId: number; step: WorkflowStep; onReopen: () => void }) {
  const [outputs, setOutputs] = useState<OutputDocument[]>([]);
  const [messages, setMessages] = useState<ChatMessageOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editContent, setEditContent] = useState("");
  const [saving, setSaving] = useState(false);
  const [threads, setThreads] = useState<ChatThread[]>([]);
  const [expandedThreads, setExpandedThreads] = useState<Set<number>>(new Set());
  const [threadMessages, setThreadMessages] = useState<Record<number, ChatMessageOut[]>>({});

  useEffect(() => {
    setLoading(true);
    Promise.all([
      api<OutputDocument[]>(`/projects/${projectId}/outputs`),
      api<ChatThread[]>(`/projects/${projectId}/chat/threads?workflow_step=${step.step_key}`),
    ]).then(([allOutputs, allThreads]) => {
      setOutputs(allOutputs.filter(o => o.output_type === step.step_key || o.output_type === `${step.step_key}_summary`));
      setThreads(allThreads);
      // Auto-expand first thread
      if (allThreads.length > 0) {
        setExpandedThreads(new Set([allThreads[0].id]));
      }
    }).catch(console.error).finally(() => setLoading(false));
  }, [projectId, step.step_key]);

  async function toggleThread(threadId: number) {
    setExpandedThreads(prev => {
      const next = new Set(prev);
      if (next.has(threadId)) next.delete(threadId);
      else next.add(threadId);
      return next;
    });
    if (!threadMessages[threadId]) {
      const msgs = await api<ChatMessageOut[]>(`/projects/${projectId}/chat/messages?thread_id=${threadId}`);
      setThreadMessages(prev => ({ ...prev, [threadId]: msgs }));
    }
  }

  async function saveEdit(id: number) {
    setSaving(true);
    try {
      await api(`/outputs/${id}`, { method: "PUT", body: JSON.stringify({ title: editTitle, content_markdown: editContent, content_json: {} }) });
      setEditingId(null);
      const refreshed = await api<OutputDocument[]>(`/projects/${projectId}/outputs`);
      setOutputs(refreshed.filter(o => o.output_type === step.step_key || o.output_type === `${step.step_key}_summary`));
    } catch (err: any) {
      console.error(err);
    } finally {
      setSaving(false);
    }
  }

  function startEdit(output: OutputDocument) {
    setEditingId(output.id);
    setEditTitle(output.title);
    setEditContent(output.content_markdown);
  }

  if (loading) return <div className="flex flex-1 items-center justify-center text-xs text-muted">Loading step review...</div>;

  const summaryOutputs = outputs.filter(o => o.output_type.endsWith("_summary"));
  const regularOutputs = outputs.filter(o => !o.output_type.endsWith("_summary"));
  const hasSummary = summaryOutputs.length > 0;
  const hasOutputs = regularOutputs.length > 0;
  const hasThreads = threads.length > 0;

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div className="shrink-0 border-b border-line bg-emerald-50/30 px-3 py-2">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-emerald-600"></span>
          <span className="text-sm font-medium">{step.label}</span>
          <span className="rounded-full bg-ink px-1.5 py-0.5 text-[9px] uppercase tracking-wider text-paper">Completed</span>
          <button
            className="ml-auto flex items-center gap-1 rounded-full border border-line px-2.5 py-1 text-[11px] text-muted hover:text-ink hover:bg-white/60 transition"
            onClick={onReopen}
            title="Reopen this step to continue chatting"
          >
            <RotateCcw className="h-3 w-3" /> Reopen Step
          </button>
        </div>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-3">
        {!hasSummary && !hasOutputs && !hasThreads && (
          <div className="studio-card p-4 text-center">
            <p className="text-xs text-muted">No outputs or conversations were saved for this step.</p>
            <p className="mt-1 text-[11px] text-muted">Reopen the step to generate content, or use the Chat panel to work on it.</p>
          </div>
        )}

        {hasSummary && (
          <div>
            <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium text-emerald-700">
              <FileText className="h-3.5 w-3.5" />
              AI Step Summary
            </div>
            <div className="space-y-2">
              {summaryOutputs.map(output => (
                <div key={output.id} className="rounded-lg border border-emerald-200/60 bg-emerald-50/20 p-2.5">
                  {editingId === output.id ? (
                    <div className="space-y-1.5">
                      <div className="flex items-center gap-1.5">
                        <input className="input flex-1 text-xs" value={editTitle} onChange={e => setEditTitle(e.target.value)} />
                        <button className="studio-button text-[11px] px-2 py-1 flex items-center gap-1" onClick={() => saveEdit(output.id)} disabled={saving}>
                          <Save className="h-3 w-3" /> {saving ? "..." : "Save"}
                        </button>
                        <button className="rounded-full border border-line px-2 py-1 text-[11px] text-muted hover:text-ink" onClick={() => setEditingId(null)}>
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                      <textarea className="input min-h-[200px] text-xs font-mono leading-5" value={editContent} onChange={e => setEditContent(e.target.value)} />
                    </div>
                  ) : (
                    <>
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs font-medium">{output.title}</span>
                        <button className="ml-auto flex items-center gap-1 text-[10px] text-muted hover:text-ink" onClick={() => startEdit(output)}>
                          <Edit3 className="h-3 w-3" /> Edit
                        </button>
                      </div>
                      <div className="mt-1.5">
                        <MarkdownText content={output.content_markdown} className="text-xs" />
                      </div>
                    </>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {hasOutputs && (
          <div>
            <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium text-muted">
              <FileText className="h-3.5 w-3.5" />
              Saved Outputs ({regularOutputs.length})
            </div>
            <div className="space-y-2">
              {regularOutputs.map(output => (
                <div key={output.id} className="rounded-lg border border-line bg-white/70 p-2.5">
                  {editingId === output.id ? (
                    <div className="space-y-1.5">
                      <div className="flex items-center gap-1.5">
                        <input className="input flex-1 text-xs" value={editTitle} onChange={e => setEditTitle(e.target.value)} />
                        <button className="studio-button text-[11px] px-2 py-1 flex items-center gap-1" onClick={() => saveEdit(output.id)} disabled={saving}>
                          <Save className="h-3 w-3" /> {saving ? "..." : "Save"}
                        </button>
                        <button className="rounded-full border border-line px-2 py-1 text-[11px] text-muted hover:text-ink" onClick={() => setEditingId(null)}>
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                      <textarea className="input min-h-[200px] text-xs font-mono leading-5" value={editContent} onChange={e => setEditContent(e.target.value)} />
                    </div>
                  ) : (
                    <>
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs font-medium">{output.title}</span>
                        <span className="rounded-full bg-stonepanel px-1.5 py-0.5 text-[9px] uppercase tracking-wider text-muted">{output.status}</span>
                        <button className="ml-auto flex items-center gap-1 text-[10px] text-muted hover:text-ink" onClick={() => startEdit(output)}>
                          <Edit3 className="h-3 w-3" /> Edit
                        </button>
                      </div>
                      <div className="mt-1.5">
                        <MarkdownText content={output.content_markdown} className="text-xs" />
                      </div>
                    </>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {hasThreads && (
          <div>
            <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium text-muted">
              <MessageSquare className="h-3.5 w-3.5" />
              Conversation History ({threads.length} {threads.length === 1 ? "chat" : "chats"})
            </div>
            <div className="space-y-2">
              {threads.map(t => {
                const isExpanded = expandedThreads.has(t.id);
                const msgs = threadMessages[t.id] || [];
                return (
                  <div key={t.id} className="rounded-lg border border-line bg-white/40">
                    <button
                      className="flex w-full items-center gap-1.5 px-2.5 py-1.5 text-left"
                      onClick={() => toggleThread(t.id)}
                    >
                      {isExpanded ? <ChevronDown className="h-3 w-3 text-muted" /> : <ChevronRight className="h-3 w-3 text-muted" />}
                      <MessageSquare className="h-3 w-3 text-muted" />
                      <span className="text-xs font-medium">{t.title || `Chat ${t.id}`}</span>
                      <span className="ml-auto text-[9px] text-muted">{t.message_count} messages</span>
                    </button>
                    {isExpanded && msgs.length > 0 && (
                      <div className="space-y-1.5 border-t border-line px-2.5 py-2">
                        {msgs.map((m, idx) => (
                          <div key={idx} className={`rounded-lg p-2.5 ${m.role === "user" ? "bg-ink text-paper" : "bg-white/60"}`}>
                            <div className="flex items-center gap-2 text-[10px] uppercase tracking-wider opacity-50">
                              {m.role === "user" ? "You" : (m.agent?.replace(/_/g, " ") || "Assistant")}
                            </div>
                            {m.role === "assistant"
                              ? <MarkdownText content={m.content} className="mt-1 text-xs" />
                              : <pre className="mt-1 whitespace-pre-wrap font-sans text-xs leading-5">{m.content}</pre>
                            }
                          </div>
                        ))}
                      </div>
                    )}
                    {isExpanded && msgs.length === 0 && (
                      <div className="border-t border-line px-2.5 py-2 text-[11px] text-muted">No messages in this chat.</div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
