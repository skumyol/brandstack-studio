"use client";
import { useEffect, useRef, useState } from "react";
import { Check, MessageSquare, RefreshCw } from "lucide-react";
import { api, FeedbackItemOut, OutputDocument } from "@/lib/api";

type Filter = "open" | "addressed" | "all";
const actionLabels: Record<string, string> = { approve: "Approved", approved: "Approved", reject: "Changes requested", rejected: "Changes requested", comment: "Comment" };

export function ClientFeedbackPanel({ projectId, revision, outputs, onOpenOutput, onCountChange, readOnly = false }: {
  readOnly?: boolean;
  projectId: number;
  revision: number;
  outputs: OutputDocument[];
  onOpenOutput: (output: OutputDocument) => void;
  onCountChange: (count: number | null) => void;
}) {
  const [items, setItems] = useState<FeedbackItemOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [errors, setErrors] = useState<Record<number, string>>({});
  const [pending, setPending] = useState<Record<number, boolean>>({});
  const pendingRef = useRef(new Set<number>());
  const [filter, setFilter] = useState<Filter>("open");
  const [attempt, setAttempt] = useState(0);
  const [notice, setNotice] = useState("");
  const requestVersion = useRef(0);
  const mounted = useRef(false);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  useEffect(() => {
    let cancelled = false;
    const request = ++requestVersion.current;
    setLoading(true);
    setLoadError("");
    api<FeedbackItemOut[]>(`/projects/${projectId}/feedback`)
      .then(result => {
        if (cancelled || request !== requestVersion.current) return;
        setItems(result);
        setLoaded(true);
        onCountChange(result.filter(item => item.status === "open").length);
      })
      .catch(err => {
        if (cancelled || request !== requestVersion.current) return;
        setLoadError(err instanceof Error ? err.message : "Could not load client feedback.");
        onCountChange(null);
      })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [projectId, revision, attempt, onCountChange]);

  async function setStatus(item: FeedbackItemOut) {
    if (pendingRef.current.has(item.id)) return;
    pendingRef.current.add(item.id);
    setPending(previous => ({ ...previous, [item.id]: true }));
    setErrors(previous => ({ ...previous, [item.id]: "" }));
    setNotice("");
    const status = item.status === "open" ? "addressed" : "open";
    try {
      const updated = await api<FeedbackItemOut>(`/feedback/${item.id}`, { method: "PATCH", body: JSON.stringify({ status }) });
      if (!mounted.current) return;
      // Invalidate an older refresh before committing the returned status.
      requestVersion.current++;
      setItems(previous => previous.map(row => row.id === item.id ? updated : row));
      setNotice(status === "addressed" ? "Feedback marked addressed. The client's original message stays in the history." : "Feedback reopened for follow-up.");
      setAttempt(value => value + 1);
    } catch (err) {
      if (mounted.current) setErrors(previous => ({ ...previous, [item.id]: err instanceof Error ? err.message : "Could not update this feedback. Try again." }));
    } finally {
      pendingRef.current.delete(item.id);
      if (mounted.current) setPending(previous => { const next = { ...previous }; delete next[item.id]; return next; });
    }
  }

  const filtered = items.filter(item => filter === "all" || (filter === "open" ? item.status === "open" : item.status !== "open"));
  return <section aria-label="Client feedback inbox" className="min-h-0 flex-1 overflow-y-auto">
    <div className="mb-4 flex items-start justify-between gap-3">
      <p className="text-sm leading-6 text-muted">{readOnly ? "Comments and decisions from the client review, with the studio's follow-up status." : "Comments and decisions from the review. Mark each one addressed when the studio has followed up."}</p>
      <button aria-label="Refresh feedback" className="flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-md border border-line hover:bg-paper" disabled={loading || Object.keys(pending).length > 0} onClick={() => setAttempt(value => value + 1)}><RefreshCw size={16} aria-hidden="true" /></button>
    </div>
    <div className="mb-4 flex flex-wrap gap-1" aria-label="Filter client feedback">
      {([['open','To address'],['addressed','Addressed'],['all','All feedback']] as const).map(([value,label]) => <button key={value} aria-pressed={filter === value} className={`min-h-11 rounded-md px-3 text-xs font-medium ${filter === value ? 'bg-ink text-paper' : 'text-muted hover:bg-paper'}`} onClick={() => setFilter(value)}>{label}</button>)}
    </div>
    {loading && <p role="status" className="mb-3 text-sm text-muted">{loaded ? "Refreshing feedback…" : "Loading client feedback…"}</p>}
    {loadError && <p role="alert" className="mb-4 rounded-md bg-red-50 p-3 text-sm text-red-700">{loadError} <button className="min-h-11 underline" onClick={() => setAttempt(value => value + 1)}>Retry feedback</button></p>}
    {notice && <p role="status" className="mb-4 rounded-md bg-paper p-3 text-sm text-accent">{notice}</p>}
    {loaded && !loading && !loadError && !filtered.length && <div className="rounded-lg border border-dashed border-line p-5">
      {filter === 'open' && items.length ? <Check className="mb-4 text-accent" size={22} aria-hidden="true" /> : <MessageSquare className="mb-4 text-accent" size={22} aria-hidden="true" />}
      <h4 className="display-title text-2xl">{filter === 'open' && items.length ? "You're up to date." : filter === 'addressed' ? 'Nothing addressed yet.' : 'Room for a conversation.'}</h4>
      <p className="mt-3 text-sm leading-6 text-muted">{filter === 'open' && items.length ? 'All feedback has been followed up. The full conversation stays in All feedback.' : filter === 'addressed' ? 'Feedback you mark addressed will appear here.' : 'Share a review link. Client comments and signed decisions will arrive here.'}</p>
    </div>}
    <div className="space-y-3">{filtered.map(item => {
      const output = outputs.find(row => row.id === item.output_document_id);
      const timestamp = item.created_at && new Date(/(?:Z|[+-]\d\d:\d\d)$/.test(item.created_at) ? item.created_at : `${item.created_at}Z`);
      return <article key={item.id} aria-label={`Feedback from ${item.stakeholder || 'Client'}`} className="rounded-lg border border-line p-4">
        <div className="flex flex-wrap items-center justify-between gap-2"><span className={`rounded-full px-2 py-1 text-xs font-medium ${['reject','rejected'].includes(item.action) ? 'bg-amber-50 text-amber-900' : ['approve','approved'].includes(item.action) ? 'bg-accent/10 text-accent' : 'bg-paper text-muted'}`}>{actionLabels[item.action] || 'Feedback'}</span><span className="text-xs text-muted">{item.status === 'open' ? 'To address' : 'Addressed'}</span></div>
        <h4 className="mt-4 break-words text-sm font-medium">{output?.title || (item.output_document_id ? 'Output no longer available' : 'Project feedback')}</h4>
        <p className="mt-2 text-xs leading-5 text-muted">{item.stakeholder || 'Client'}{timestamp && !Number.isNaN(timestamp.getTime()) ? ` · ${timestamp.toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'})}` : ''}</p>
        <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-6">{item.feedback_text || 'Decision recorded without additional notes.'}</p>
        {errors[item.id] && <p role="alert" className="mt-3 text-sm text-red-700">{errors[item.id]}</p>}
        <div className="mt-4 flex flex-wrap items-center gap-3">{!readOnly && <button className="studio-button-secondary px-3 text-xs" disabled={pending[item.id]} onClick={() => void setStatus(item)}>{pending[item.id] ? 'Saving…' : item.status === 'open' ? 'Mark addressed' : 'Reopen feedback'}</button>}{output && <button className="min-h-11 text-xs text-accent underline underline-offset-4" onClick={() => onOpenOutput(output)}>Open output</button>}</div>
      </article>;
    })}</div>
  </section>;
}
