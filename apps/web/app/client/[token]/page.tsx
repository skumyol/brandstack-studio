"use client";
import { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowDown, ArrowUpRight, Check, ChevronDown, FileText } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { ClientPortalLayout } from "@/components/client/ClientPortalLayout";
import { FeedbackActions } from "@/components/client/FeedbackActions";
import { SignatureModal } from "@/components/client/SignatureModal";
import { MarkdownText } from "@/components/workspace/MarkdownText";

type Output = { id: number; title: string; output_type: string; content_markdown: string; status: string };
type Feedback = { id: number; action: string; feedback_text: string; output_document_id: number | null; stakeholder?: string };
type View = { project_name: string; project_type: string; client_name: string; role: string; welcome_message: string; branding: { logo_url: string; primary_color: string; secondary_color: string; font: string }; outputs: Output[] };
const statusLabel: Record<string, string> = { reviewed: "For your review", approved: "Approved", used_in_deck: "In presentation", rejected: "Changes requested", draft: "Draft" };
const actionLabel: Record<string, string> = { approve: "Approved", approved: "Approved", reject: "Changes requested", rejected: "Changes requested", comment: "Comment" };

export default function ClientViewPage() {
  const params = useParams<{ token: string }>();
  return <ClientReview key={params.token} token={params.token} />;
}

function ClientReview({ token }: { token: string }) {
  const [view, setView] = useState<View | null>(null);
  const [feedback, setFeedback] = useState<Feedback[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [accessFailed, setAccessFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [feedbackError, setFeedbackError] = useState("");
  const [feedbackLoading, setFeedbackLoading] = useState(true);
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [commentOpen, setCommentOpen] = useState<Set<number>>(new Set());
  const [drafts, setDrafts] = useState<Record<number, string>>({});
  const draftsRef = useRef(drafts);
  const [sending, setSending] = useState<Record<number, boolean>>({});
  const pending = useRef(new Set<number>());
  const [commentErrors, setCommentErrors] = useState<Record<number, string>>({});
  const [decision, setDecision] = useState<{ outputId: number; action: "approve" | "reject"; trigger: HTMLButtonElement } | null>(null);
  const [notice, setNotice] = useState("");
  const mounted = useRef(false);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => {
    let cancelled = false;
    setLoadError(""); setLoading(true);
    api<View>(`/client/${token}`).then(result => {
      if (cancelled) return;
      setView(result); setAccessFailed(false);
    }).catch(err => {
      if (cancelled) return;
      setLoadError(err instanceof Error ? err.message : "Could not open the review. Please try again.");
      setAccessFailed(err instanceof ApiError && [403,404].includes(err.status));
    }).finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [token, attempt]);
  useEffect(() => { void refreshFeedback(); }, [token]);
  async function refreshFeedback() {
    setFeedbackLoading(true); setFeedbackError("");
    try { const result = await api<Feedback[]>(`/client/${token}/feedback`); if (mounted.current) setFeedback(result); }
    catch (err) { if (mounted.current) setFeedbackError(err instanceof Error ? err.message : "Could not load the feedback history."); }
    finally { if (mounted.current) setFeedbackLoading(false); }
  }
  function updateDraft(id: number, value: string) {
    draftsRef.current = { ...draftsRef.current, [id]: value };
    setDrafts(draftsRef.current);
  }
  async function sendComment(outputId: number) {
    const submitted = draftsRef.current[outputId]?.trim();
    if (!submitted || pending.current.has(outputId)) return;
    const draftAtSend = draftsRef.current[outputId];
    pending.current.add(outputId);
    setSending(previous => ({ ...previous, [outputId]: true }));
    setCommentErrors(previous => ({ ...previous, [outputId]: "" })); setNotice("");
    try {
      await api(`/client/${token}/feedback`, { method: "POST", body: JSON.stringify({ feedback_text: submitted, output_document_id: outputId, action: "comment" }) });
      if (!mounted.current) return;
      if (draftsRef.current[outputId] === draftAtSend) {
        updateDraft(outputId, "");
        setCommentOpen(previous => { const next = new Set(previous); next.delete(outputId); return next; });
        setNotice("Your comment was sent to the studio.");
      } else setNotice("Your comment was sent. Your newer draft is still here.");
      void refreshFeedback();
    } catch (err) { if (mounted.current) setCommentErrors(previous => ({ ...previous, [outputId]: err instanceof Error ? err.message : "Could not send your comment. Please try again." })); }
    finally { pending.current.delete(outputId); if (mounted.current) setSending(previous => ({ ...previous, [outputId]: false })); }
  }
  async function sign(name: string, notes: string) {
    if (!decision) return;
    const submitted = decision;
    await api(`/client/${token}/outputs/${submitted.outputId}/${submitted.action}`, { method: "POST", body: JSON.stringify({ signer_name: name, signature_text: name, comment: notes, agreed: true }) });
    if (!mounted.current) return;
    setDecision(null);
    setNotice(submitted.action === "approve" ? "Your approval was recorded and shared with the studio." : "Your request for changes was recorded and shared with the studio.");
    setView(previous => previous && ({ ...previous, outputs: previous.outputs.map(output => output.id === submitted.outputId ? { ...output, status: submitted.action === "approve" ? "approved" : "rejected" } : output) }));
    void refreshFeedback();
  }
  if (!view || accessFailed) return <main className="page-container flex min-h-dvh max-w-2xl flex-col justify-center">
    <p className="label mb-5">Project review</p>
    {loading ? <><h1 className="display-title text-4xl">Preparing your review.</h1><p role="status" className="mt-4 text-sm text-muted">Loading the project and shared work…</p></> : <><h1 className="display-title text-4xl">{accessFailed ? "This review link is unavailable." : "We couldn’t open the review."}</h1><p role="alert" className="mt-5 text-sm leading-6 text-muted">{accessFailed ? "The link may have expired or been withdrawn. Ask the studio for a fresh review link." : loadError}</p>{!accessFailed && <button className="studio-button mt-6 w-fit" onClick={() => setAttempt(value => value + 1)}>Retry review</button>}</>}
  </main>;
  const approved = view.outputs.filter(output => output.status === "approved").length;
  return <ClientPortalLayout branding={view.branding}><main className="min-h-dvh">
    <div className="border-b border-current/15"><div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-3 px-5 py-5 sm:px-10">
      {view.branding.logo_url ? <img className="h-9 max-w-48 object-contain" src={`${process.env.NEXT_PUBLIC_API_BASE_URL || "/api"}${view.branding.logo_url}`} alt="Studio logo" /> : <span className="text-sm font-medium">{view.client_name || "Project review"}</span>}
      <span className="text-xs uppercase tracking-[.16em]">{view.role === "commenter" ? "Client review" : "View-only review"}</span>
    </div></div>
    <div className="mx-auto max-w-[1200px] px-5 py-10 sm:px-10 sm:py-14">
      <header className="mb-12 grid gap-7 lg:grid-cols-[minmax(0,1fr)_240px] lg:items-end">
        <div><p className="mb-4 text-xs uppercase tracking-[.14em]">{view.project_type} branding / Shared with you</p><h1 className="display-title max-w-3xl break-words text-5xl sm:text-6xl">{view.project_name}</h1><p className="mt-6 max-w-2xl text-base leading-7 opacity-80">{view.welcome_message || "Review the direction, share your thoughts, and help shape what comes next."}</p></div>
        <div><Link className="studio-button-secondary w-full" href={`/client/${token}/presentation`}>Guided presentation<ArrowUpRight size={16} aria-hidden="true" /></Link><p className="mt-3 text-center text-xs">{approved} of {view.outputs.length} outputs approved</p></div>
      </header>
      {loadError && <p role="alert" className="mb-5 rounded-md bg-red-50 p-4 text-sm text-red-700">{loadError} <button className="underline" onClick={() => setAttempt(value => value + 1)}>Retry review</button></p>}
      {notice && <div role="status" className="mb-6 flex items-start gap-3 rounded-md border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900"><Check size={18} className="shrink-0" aria-hidden="true" />{notice}</div>}
      <div className="grid items-start gap-8 lg:grid-cols-[220px_minmax(0,1fr)]">
        <aside className="lg:sticky lg:top-8"><h2 className="text-xs uppercase tracking-[.14em]">In this review</h2><p className="mt-3 text-sm leading-6 opacity-75">{view.role === "commenter" ? "Read each direction, then approve it, request changes, or leave a comment." : "Browse the work shared by your studio. This link allows viewing only."}</p><nav aria-label="Review contents" className="mt-5 space-y-1">{view.outputs.map((output,index) => <a key={output.id} className="flex min-h-11 items-start gap-3 rounded-md py-3 text-sm hover:underline" href={`#output-${output.id}`}><span className="text-xs opacity-60">{String(index+1).padStart(2,"0")}</span><span className="break-words">{output.title}</span></a>)}</nav><a href="#feedback-history" className="mt-5 inline-flex min-h-11 items-center gap-2 text-sm underline underline-offset-4">Feedback history<ArrowDown size={14} aria-hidden="true" /></a></aside>
        <div className="min-w-0 space-y-5">
          {view.outputs.map((output,index) => <article id={`output-${output.id}`} key={output.id} className="scroll-mt-6 rounded-lg border border-line bg-white text-ink">
            <div className="p-5 sm:p-7"><div className="mb-4 flex flex-wrap items-center justify-between gap-3 text-xs"><span className="uppercase tracking-[.12em] text-muted">{String(index+1).padStart(2,"0")} / {output.output_type.replace(/_/g," ")}</span><span className={`rounded-full px-3 py-1 ${output.status === "approved" ? "bg-emerald-50 text-emerald-800" : "bg-stonepanel text-ink"}`}>{statusLabel[output.status] || output.status}</span></div>
            <h2 className="text-xl font-medium leading-snug sm:text-2xl">{output.title}</h2>
            <button className="mt-4 inline-flex min-h-11 items-center gap-2 text-sm font-medium text-accent hover:underline" aria-expanded={expanded.has(output.id)} aria-controls={`content-${output.id}`} onClick={() => setExpanded(previous => { const next = new Set(previous); next.has(output.id) ? next.delete(output.id) : next.add(output.id); return next; })}>{expanded.has(output.id) ? "Close reading" : "Read direction"}<ChevronDown size={16} className={expanded.has(output.id) ? "rotate-180" : ""} aria-hidden="true" /></button></div>
            {expanded.has(output.id) && <div id={`content-${output.id}`} className="border-t border-line p-5 sm:p-7"><MarkdownText content={output.content_markdown} className="client-prose text-base" />{view.role === "commenter" && <div className="mt-8 border-t border-line pt-6"><FeedbackActions approved={output.status === "approved"} onAction={(action, trigger) => action === "comment" ? setCommentOpen(previous => new Set([...previous, output.id])) : setDecision({ outputId: output.id, action, trigger })} />
              {commentOpen.has(output.id) && <form className="mt-5" onSubmit={event => { event.preventDefault(); void sendComment(output.id); }} aria-busy={!!sending[output.id]}><label htmlFor={`comment-${output.id}`} className="label">Comment on {output.title}</label><textarea autoFocus id={`comment-${output.id}`} rows={3} required className="input mt-2" value={drafts[output.id] || ""} onChange={e => updateDraft(output.id,e.target.value)} placeholder="What feels right? What needs another look?" />{commentErrors[output.id] && <p role="alert" className="mt-3 text-sm text-red-700">{commentErrors[output.id]}</p>}<div className="mt-3 flex gap-3"><button className="studio-button" disabled={!!sending[output.id] || !drafts[output.id]?.trim()}>{sending[output.id] ? "Sending…" : "Send comment"}</button><button type="button" className="studio-button-secondary" disabled={!!sending[output.id]} onClick={() => setCommentOpen(previous => { const next = new Set(previous); next.delete(output.id); return next; })}>Close draft</button></div></form>}
            </div>}</div>}
          </article>)}
          {!view.outputs.length && <div className="rounded-lg border border-dashed border-line bg-white p-8 text-ink"><FileText size={28} strokeWidth={1.25} className="mb-5 text-accent" aria-hidden="true" /><h2 className="display-title text-3xl">The work is taking shape.</h2><p className="mt-4 text-sm leading-6 text-muted">There are no shared outputs yet. Your studio will let you know when the first direction is ready.</p></div>}
          <section id="feedback-history" aria-labelledby="feedback-heading" className="scroll-mt-6 rounded-lg border border-line bg-white p-5 text-ink sm:p-7"><h2 id="feedback-heading" className="text-xl font-medium">Feedback history</h2>{feedbackLoading && <p role="status" className="mt-4 text-sm text-muted">Loading feedback…</p>}{feedbackError && <p role="alert" className="mt-4 text-sm text-red-700">{feedbackError} <button className="underline" onClick={() => void refreshFeedback()}>Retry feedback</button></p>}{!feedbackLoading && !feedbackError && !feedback.length && <p className="mt-4 text-sm leading-6 text-muted">No feedback yet. Comments and decisions shared with the studio will appear here.</p>}
            <div className="mt-5 space-y-4">{feedback.map(item => <div key={item.id} className="border-t border-line pt-4"><div className="flex flex-wrap items-center gap-2 text-xs text-muted"><span className="font-medium text-ink">{actionLabel[item.action] || item.action}</span>{item.output_document_id && <><span aria-hidden="true">/</span><span>{view.outputs.find(output => output.id === item.output_document_id)?.title || "Project direction"}</span></>}</div><p className="mt-2 whitespace-pre-wrap break-words text-sm leading-6">{item.feedback_text || "Decision recorded."}</p></div>)}</div>
          </section>
        </div>
      </div>
    </div>{decision && <SignatureModal returnFocusTo={decision.trigger} action={decision.action} onSubmit={sign} onClose={() => setDecision(null)} />}
  </main></ClientPortalLayout>;
}
