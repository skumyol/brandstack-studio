"use client";
import { useCallback, useEffect, useId, useMemo, useState } from "react";
import {
  AgentEvent, ArtifactOut, JobOut, KnowledgeRecord, ResearchNote,
  acknowledgeArtifact, approveJob, generateArtifacts, knowledgeHistory, listArtifacts, listJobs, listKnowledge, listResearch,
  patchKnowledge, rejectJob, requestResearch, retryJob,
} from "@/lib/api";
import { humanize } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { ArtifactEditor, statusLabel } from "@/components/workspace/ArtifactEditor";

type Section = "overview" | "decisions" | "research" | "work" | "deliverables" | "review";
const SECTIONS: [Section, string][] = [["overview", "Overview"], ["decisions", "Confirmed decisions"], ["research", "Research & sources"], ["work", "Active work"], ["deliverables", "Deliverables"], ["review", "Items to review"]];
const AUTHORITY: Record<KnowledgeRecord["authority"], string> = { user_confirmed: "Confirmed by you", user_stated: "Your words", source_supported: "From a source", inferred: "Inferred" };
const JOB_LABEL: Record<string, string> = { "memory.curate": "Updating project notes", "source.process": "Reading an uploaded file", "source.reprocess": "Re-reading pages", "research.run": "Researching", "critique.run": "Reviewing a draft", "artifact.generate": "Drafting directions", "embeddings.reindex": "Refreshing search" };

// Noun phrases for sentences ("Research is waiting for your OK"); JOB_LABEL above is the present-participle form for activity lists.
const JOB_NOUN: Record<string, string> = { "memory.curate": "Updating project notes", "source.process": "Reading an uploaded file", "source.reprocess": "Re-reading pages", "research.run": "Research", "critique.run": "The draft review", "artifact.generate": "Drafting directions", "embeddings.reindex": "Refreshing search" };
const jobNoun = (kind: string) => JOB_NOUN[kind] || humanize(kind);

export type IntelligenceData = { records: KnowledgeRecord[]; revision: number; setAside: KnowledgeRecord[]; jobs: JobOut[]; research: ResearchNote[]; artifacts: ArtifactOut[] };

export function useIntelligence(projectId: number, events: AgentEvent[]) {
  const [data, setData] = useState<IntelligenceData>({ records: [], revision: 0, setAside: [], jobs: [], research: [], artifacts: [] });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const refresh = useCallback(async () => {
    try {
      const [k, rej, jobs, research, artifacts] = await Promise.all([listKnowledge(projectId), listKnowledge(projectId, "rejected"), listJobs(projectId), listResearch(projectId), listArtifacts(projectId)]);
      setData({ records: k.records, revision: k.revision, setAside: rej.records, jobs, research, artifacts }); setError("");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not load project intelligence."); }
    finally { setLoading(false); }
  }, [projectId]);
  useEffect(() => { setLoading(true); void refresh(); }, [refresh]);
  // Any new agent event means something changed server-side.
  const lastEvent = events.length ? events[events.length - 1].id : 0;
  useEffect(() => { if (lastEvent) void refresh(); }, [lastEvent, refresh]);
  return { data, error, loading, refresh };
}

export function reviewCount(d: IntelligenceData): number {
  return d.records.filter(r => r.status === "proposed").length + d.jobs.filter(j => j.status === "awaiting_approval" || j.status === "dead").length
    + d.artifacts.filter(a => a.stale || a.status === "user_review").length;
}

export function IntelligencePanel({ projectId, canEdit = true, data, error, loading, refresh, initialSection = "overview" }: { projectId: number; canEdit?: boolean; data: IntelligenceData; error: string; loading: boolean; refresh: () => Promise<void>; initialSection?: Section }) {
  const [section, setSection] = useState<Section>(initialSection);
  const panelId = useId();
  const [openArtifact, setOpenArtifact] = useState<number | null>(null);
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [question, setQuestion] = useState("");
  const [brief, setBrief] = useState("");
  const [history, setHistory] = useState<Record<number, KnowledgeRecord[]>>({});
  const review = reviewCount(data);
  const byId = useMemo(() => new Map(data.records.map(r => [r.id, r])), [data.records]);
  const proposals = data.records.filter(r => r.status === "proposed");
  const live = data.records.filter(r => r.status === "accepted");
  const decisions = live.filter(r => r.category === "decision" || r.category === "constraint");

  async function act(key: string, fn: () => Promise<unknown>, ok = "") {
    setBusy(key); setNotice("");
    try { await fn(); if (ok) setNotice(ok); await refresh(); }
    catch (e) { setNotice(e instanceof Error ? e.message : "That did not go through."); await refresh(); }
    finally { setBusy(""); }
  }
  const decide = (r: KnowledgeRecord, op: "accept" | "reject") => act(`k${r.id}`, () => patchKnowledge(projectId, data.revision, [{ op, target_id: r.id, reason: op === "reject" ? "Declined in review" : "" }]));
  const showHistory = async (id: number) => { if (history[id]) { setHistory(h => { const n = { ...h }; delete n[id]; return n; }); return; } setHistory(h => ({ ...h, [id]: [] })); try { const chain = await knowledgeHistory(projectId, id); setHistory(h => ({ ...h, [id]: chain })); } catch { /* leave empty */ } };

  const Row = ({ r }: { r: KnowledgeRecord }) => <li className="rounded-md border border-line p-2.5 text-sm">
    <p className="text-xs text-muted">{humanize(r.subject)} · {humanize(r.category)} · {AUTHORITY[r.authority]}</p>
    <p className="mt-0.5">{r.content}</p>
    {r.reason && <p className="mt-0.5 text-xs text-muted">Why: {r.reason}</p>}
    {r.supersedes_id && <button className="mt-1 text-xs text-accent underline" onClick={() => void showHistory(r.id)}>{history[r.id] ? "Hide history" : "Show earlier versions"}</button>}
    {history[r.id]?.length > 0 && <ol className="mt-1 space-y-0.5 border-l border-line pl-2 text-xs text-muted">{history[r.id].map(h => <li key={h.id}>{h.content}{h.status === "superseded" ? " (replaced)" : ""}</li>)}</ol>}
  </li>;

  return (
    <Tabs value={section} onValueChange={value => setSection(value as Section)} className="h-full min-h-0 gap-0" data-testid="intelligence-panel">
      <TabsList aria-label="Project intelligence" className="intelligence-tabs">
        {SECTIONS.map(([key, label]) => <TabsTrigger key={key} value={key} id={`${panelId}-${key}`} aria-controls={`${panelId}-body`}>{label}{key === "review" && review > 0 && <span className="ml-1.5 rounded-full bg-accent px-1.5 text-[11px] text-white" aria-label={`${review} to review`}>{review}</span>}</TabsTrigger>)}
      </TabsList>
      <TabsContent value={section} id={`${panelId}-body`} aria-labelledby={`${panelId}-${section}`} className="workspace-scroll min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
        {error && <p role="alert" className="rounded-md bg-red-50 p-2 text-sm text-red-700">{error} <button className="underline" onClick={() => void refresh()}>Retry</button></p>}
        {notice && <p role="status" className="rounded-md bg-stonepanel p-2 text-sm">{notice}</p>}
        {loading && <p role="status" className="text-sm text-muted">Loading…</p>}

        {section === "overview" && <>
          <p className="text-sm text-muted">{live.length ? `The team is tracking ${live.length} confirmed or stated point${live.length === 1 ? "" : "s"} about this project. They update as you talk and upload files.` : "Nothing recorded yet. Tell the strategist about the project, or drop in a brief, and it will fill in here."}</p>
          {(["fact", "constraint", "preference", "decision", "hypothesis"] as const).map(cat => { const items = live.filter(r => r.category === cat); return items.length ? <div key={cat}><h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">{humanize(cat)}s</h3><ul className="space-y-2">{items.map(r => <Row key={r.id} r={r} />)}</ul></div> : null; })}
        </>}

        {section === "decisions" && <>
          {decisions.length === 0 && <p className="text-sm text-muted">No decisions or constraints yet.</p>}
          <ul className="space-y-2">{decisions.map(r => <Row key={r.id} r={r} />)}</ul>
          {data.setAside.length > 0 && <div><h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">Set aside</h3><ul className="space-y-2">{data.setAside.map(r => <li key={r.id} className="rounded-md border border-line p-2.5 text-sm"><p>{r.content}</p>{r.reason && <p className="text-xs text-muted">Why not: {r.reason}</p>}</li>)}</ul></div>}
        </>}

        {section === "research" && <>
          {canEdit && <form className="space-y-2" onSubmit={e => { e.preventDefault(); if (question.trim().length >= 8) void act("research", async () => { await requestResearch(projectId, question.trim()); setQuestion(""); }, "Research started. Results will appear here."); }}>
            <label className="label" htmlFor="research-q">Ask for research</label>
            <input id="research-q" className="input w-full" value={question} onChange={e => setQuestion(e.target.value)} placeholder="e.g. How are boutique hotels in Lisbon positioning?" />
            <Button size="sm" type="submit" disabled={busy === "research" || question.trim().length < 8}>Start research</Button>
          </form>}
          {data.research.length === 0 && <p className="text-sm text-muted">No research yet.</p>}
          {data.research.map(n => <article key={n.id} className="rounded-md border border-line p-3 text-sm">
            <h3 className="font-medium">{n.question}</h3>
            <p className="text-xs text-muted">{n.status === "done" ? `Researched ${n.researched_on}` : humanize(n.status)} · evidence only, not a conclusion</p>
            {n.summary && <p className="mt-2">{n.summary}</p>}
            {n.findings.length > 0 && <ul className="mt-2 space-y-1.5">{n.findings.map((f, i) => <li key={i}>{f.claim} <span className="text-xs text-muted">{f.source_ids.map(id => { const s = n.sources.find(x => x.id === id); return s?.url ? <a key={id} className="mr-1 text-accent underline" href={s.url} target="_blank" rel="noreferrer noopener">[{id}]</a> : <span key={id} className="mr-1">[{id}]</span>; })}({f.evidence.join(", ")})</span></li>)}</ul>}
            {n.contradictions.length > 0 && <p className="mt-2 text-xs text-muted">Sources disagree on: {n.contradictions.map(c => c.topic).join("; ")}</p>}
            {n.gaps.length > 0 && <p className="mt-1 text-xs text-muted">Still unknown: {n.gaps.join("; ")}</p>}
          </article>)}
        </>}

        {section === "work" && <>
          {data.jobs.filter(j => ["queued", "running", "awaiting_approval"].includes(j.status)).length === 0 && <p className="text-sm text-muted">Nothing running right now.</p>}
          <ul className="space-y-2">{data.jobs.filter(j => ["queued", "running", "awaiting_approval"].includes(j.status)).map(j => <li key={j.id} className="flex items-center gap-2 rounded-md border border-line p-2.5 text-sm"><span className={`h-1.5 w-1.5 rounded-full ${j.status === "running" ? "animate-pulse bg-accent" : "bg-muted"}`} aria-hidden="true" /><span className="flex-1">{JOB_LABEL[j.kind] || humanize(j.kind)}</span><span className="text-xs text-muted">{j.status === "awaiting_approval" ? "Needs your OK" : humanize(j.status)}</span></li>)}</ul>
        </>}

        {section === "deliverables" && <>
          {canEdit && <form className="space-y-2" onSubmit={e => { e.preventDefault(); if (brief.trim().length >= 4) void act("gen", async () => { await generateArtifacts(projectId, { kind: "positioning", instructions: brief.trim(), count: 3 }); setBrief(""); }, "Drafting three positioning directions…"); }}>
            <label className="label" htmlFor="gen-brief">Explore positioning directions</label>
            <input id="gen-brief" className="input w-full" value={brief} onChange={e => setBrief(e.target.value)} placeholder="Anything to steer them? e.g. lean into the neighbourhood" />
            <Button size="sm" type="submit" disabled={busy === "gen" || brief.trim().length < 4}>Draft 3 directions</Button>
          </form>}
          {data.artifacts.length === 0 && <p className="text-sm text-muted">No deliverables yet.</p>}
          <ul className="space-y-2">{data.artifacts.map(a => <li key={a.id} className={`rounded-md border p-2.5 text-sm ${a.status === "superseded" ? "border-line opacity-70" : "border-line"}`}>
            <button className="w-full text-left" onClick={() => setOpenArtifact(a.id)} aria-label={`Open ${a.title}`}><span className="font-medium">{a.title}</span><span className="block text-xs text-muted">{humanize(a.kind)} · {statusLabel(a.status)} · v{a.version}</span></button>
            {a.stale && <p className="mt-1 text-xs text-accent">May need revisiting</p>}
          </li>)}</ul>
        </>}

        {section === "review" && <>
          {review === 0 && <p className="text-sm text-muted">Nothing needs your attention.</p>}
          {proposals.length > 0 && <div><h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">Proposed notes</h3><ul className="space-y-2">{proposals.map(r => { const conflict = r.conflicts_with_id ? byId.get(r.conflicts_with_id) : undefined; return <li key={r.id} className="rounded-md border border-line p-2.5 text-sm">
            <p className="text-xs text-muted">{humanize(r.subject)} · {AUTHORITY[r.authority]}</p><p className="mt-0.5">{r.content}</p>
            {conflict && <p className="mt-1 rounded bg-stonepanel p-1.5 text-xs">This would replace: “{conflict.content}”{conflict.authority === "user_confirmed" ? " (you confirmed it earlier)" : ""}</p>}
            {canEdit && <div className="mt-2 flex gap-2"><Button size="sm" disabled={busy === `k${r.id}`} onClick={() => void decide(r, "accept")}>{conflict ? "Use this instead" : "Accept"}</Button><Button size="sm" variant="outline" disabled={busy === `k${r.id}`} onClick={() => void decide(r, "reject")}>{conflict ? "Keep current" : "Decline"}</Button></div>}
          </li>; })}</ul></div>}
          {data.jobs.filter(j => j.status === "awaiting_approval").map(j => <div key={j.id} className="rounded-md border border-line p-2.5 text-sm"><p>{jobNoun(j.kind)} is waiting for your OK.</p>{canEdit && <div className="mt-2 flex gap-2"><Button size="sm" onClick={() => void act(`j${j.id}`, () => approveJob(projectId, j.id), "Approved.")}>Approve</Button><Button size="sm" variant="outline" onClick={() => void act(`j${j.id}`, () => rejectJob(projectId, j.id))}>Decline</Button></div>}</div>)}
          {data.jobs.filter(j => j.status === "dead").map(j => <div key={j.id} className="rounded-md border border-red-200 p-2.5 text-sm"><p>{jobNoun(j.kind)} failed.</p><p className="text-xs text-muted">{j.error}</p>{canEdit && <Button size="sm" variant="outline" className="mt-2" onClick={() => void act(`j${j.id}`, () => retryJob(projectId, j.id), "Retrying.")}>Retry</Button>}</div>)}
          {data.artifacts.filter(a => a.status === "user_review").map(a => <div key={a.id} className="rounded-md border border-line p-2.5 text-sm"><p>“{a.title}” is ready for your review.</p><Button size="sm" className="mt-2" onClick={() => setOpenArtifact(a.id)}>Open</Button></div>)}
          {data.artifacts.filter(a => a.stale).map(a => <div key={`s${a.id}`} className="rounded-md border border-accent/40 p-2.5 text-sm"><p>“{a.title}” may be out of date.</p><p className="whitespace-pre-line text-xs text-muted">{a.stale_reason}</p><div className="mt-2 flex gap-2"><Button size="sm" onClick={() => setOpenArtifact(a.id)}>Review</Button>{canEdit && <Button size="sm" variant="outline" onClick={() => void act(`a${a.id}`, () => acknowledgeArtifact(projectId, a.id))}>Keep as is</Button>}</div></div>)}
        </>}
      </TabsContent>
      <ArtifactEditor projectId={projectId} artifactId={openArtifact} siblings={data.artifacts} onClose={() => setOpenArtifact(null)} onChanged={() => void refresh()} />
    </Tabs>
  );
}
