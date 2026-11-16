"use client";
import { useCallback, useEffect, useState } from "react";
import { ArtifactOut, ArtifactStatus, acceptArtifactSection, acknowledgeArtifact, approveArtifact, editArtifactSection, getArtifact, requestArtifactReview, transitionArtifact } from "@/lib/api";
import { humanize } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const NEXT: Partial<Record<ArtifactStatus, { to: ArtifactStatus; label: string }[]>> = {
  exploring: [{ to: "drafting", label: "Start drafting" }],
  drafting: [{ to: "internal_review", label: "Send for internal review" }],
  internal_review: [{ to: "user_review", label: "Skip to my review" }],
  user_review: [{ to: "drafting", label: "Back to drafting" }],
  approved: [{ to: "drafting", label: "Reopen" }],
};
export const statusLabel = (s: ArtifactStatus) => ({ exploring: "Exploring", drafting: "Drafting", internal_review: "Internal review", user_review: "Your review", approved: "Approved", superseded: "Set aside" })[s];

export function ArtifactEditor({ projectId, artifactId, siblings, onClose, onChanged }: { projectId: number; artifactId: number | null; siblings: ArtifactOut[]; onClose: () => void; onChanged: () => void }) {
  const [art, setArt] = useState<ArtifactOut | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [reason, setReason] = useState("");
  const [setAside, setSetAside] = useState<Record<number, string>>({});
  const load = useCallback(async () => {
    if (artifactId == null) return;
    try { setArt(await getArtifact(projectId, artifactId)); setError(""); } catch (e) { setError(e instanceof Error ? e.message : "Could not open this deliverable."); }
  }, [projectId, artifactId]);
  useEffect(() => { setArt(null); setDrafts({}); setReason(""); setSetAside({}); void load(); }, [load]);

  async function run(action: () => Promise<ArtifactOut | unknown>, savedSectionId?: string) {
    setBusy(true); setError("");
    try { const out = await action(); if (out && typeof out === "object" && "sections" in (out as object)) setArt(out as ArtifactOut); else await load(); if (savedSectionId) setDrafts(d => { const n = { ...d }; delete n[savedSectionId]; return n; }); onChanged(); }
    catch (e) { setError(e instanceof Error ? e.message : "That did not go through. Reload and try again."); await load(); }
    finally { setBusy(false); }
  }
  const others = siblings.filter(s => art && s.id !== art.id && s.kind === art.kind && s.status !== "superseded" && s.status !== "approved");
  const editable = !!art && art.status !== "superseded";
  return (
    <Dialog open={artifactId != null} onOpenChange={open => { if (!open) onClose(); }}>
      <DialogContent className="flex max-h-[calc(100dvh-24px)] flex-col gap-0 overflow-hidden p-0 sm:max-w-3xl">
        <DialogHeader className="shrink-0 border-b border-line p-4 sm:p-5">
          <DialogTitle className="display-title text-xl">{art?.title || "Deliverable"}</DialogTitle>
          <DialogDescription>{art ? `${humanize(art.kind)} · version ${art.version} · ${statusLabel(art.status)}` : "Loading…"}</DialogDescription>
        </DialogHeader>
        <div className="workspace-scroll min-h-0 flex-1 space-y-4 overflow-y-auto p-4 sm:p-5">
          {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}
          {art?.stale && <div role="status" className="rounded-md border border-accent/40 bg-stonepanel p-3 text-sm"><p className="font-medium">This may be out of date</p><p className="mt-1 whitespace-pre-line text-muted">{art.stale_reason}</p><Button size="sm" variant="outline" className="mt-2" disabled={busy} onClick={() => run(() => acknowledgeArtifact(projectId, art.id))}>Keep as is</Button></div>}
          {art?.critiques?.map(c => c.issues.length > 0 && <div key={c.id} className="rounded-md border border-line p-3 text-sm"><p className="font-medium">Concerns raised in review</p><ul className="mt-2 space-y-2">{c.issues.map((i, n) => <li key={n}><span className="mr-2 rounded bg-stonepanel px-1.5 py-0.5 text-xs">{i.severity}</span>{i.rationale}{i.suggestion && <span className="block text-muted">Suggestion: {i.suggestion}</span>}{i.stance === "defended" && <span className="block text-muted">The strategist stands by this: {i.note}</span>}</li>)}</ul>{c.missing_evidence.length > 0 && <p className="mt-2 text-muted">Evidence that would help: {c.missing_evidence.join("; ")}</p>}</div>)}
          {art?.sections?.map(s => {
            const draft = drafts[s.id] ?? s.body;
            const dirty = draft !== s.body;
            return <section key={s.id} aria-label={s.title} className="rounded-md border border-line p-3">
              <div className="mb-2 flex items-center gap-2"><h3 className="min-w-0 flex-1 text-sm font-semibold">{s.title}</h3>{s.status === "accepted" && <span className="rounded bg-stonepanel px-1.5 py-0.5 text-xs text-accent">Accepted</span>}</div>
              <textarea className="input min-h-24 w-full" aria-label={`${s.title} text`} value={draft} disabled={!editable || busy} onChange={e => setDrafts(d => ({ ...d, [s.id]: e.target.value }))} />
              {editable && <div className="mt-2 flex flex-wrap gap-2">
                <Button size="sm" disabled={!dirty || busy || !draft.trim()} onClick={() => run(() => editArtifactSection(projectId, art!.id, s.id, draft, art!.version), s.id)}>Save section</Button>
                <Button size="sm" variant="outline" disabled={dirty || busy} onClick={() => run(() => acceptArtifactSection(projectId, art!.id, s.id, art!.version, s.status !== "accepted"))}>{s.status === "accepted" ? "Reopen" : "Accept section"}</Button>
              </div>}
            </section>;
          })}
          {art && art.status === "user_review" && <section aria-label="Approve" className="rounded-md border border-accent/40 p-3">
            <h3 className="text-sm font-semibold">Approve this direction</h3>
            <label className="label mt-2" htmlFor="approve-reason">Why this one?</label>
            <input id="approve-reason" className="input w-full" value={reason} onChange={e => setReason(e.target.value)} placeholder="The decision is remembered with your reason" />
            {others.length > 0 && <div className="mt-3 space-y-2"><p className="text-xs text-muted">Set aside these competing directions (optional, with a reason so they are not suggested again):</p>{others.map(o => <div key={o.id} className="flex items-center gap-2"><input id={`aside-${o.id}`} type="checkbox" checked={o.id in setAside} onChange={e => setSetAside(prev => { const n = { ...prev }; if (e.target.checked) n[o.id] = ""; else delete n[o.id]; return n; })} /><label htmlFor={`aside-${o.id}`} className="w-40 truncate text-sm">{o.title}</label>{o.id in setAside && <input className="input min-w-0 flex-1" aria-label={`Why set aside ${o.title}`} value={setAside[o.id]} onChange={e => setSetAside(prev => ({ ...prev, [o.id]: e.target.value }))} placeholder="Reason" />}</div>)}</div>}
            <Button className="mt-3" disabled={busy} onClick={() => run(() => approveArtifact(projectId, art.id, { reason, set_aside: Object.entries(setAside).map(([id, r]) => ({ artifact_id: Number(id), reason: r })) }))}>Approve</Button>
          </section>}
        </div>
        {art && <div className="flex shrink-0 flex-wrap items-center gap-2 border-t border-line p-3 sm:px-5">
          {(NEXT[art.status] || []).map(n => <Button key={n.to} size="sm" variant="outline" disabled={busy} onClick={() => run(() => transitionArtifact(projectId, art.id, n.to))}>{n.label}</Button>)}
          {art.status !== "superseded" && <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(() => requestArtifactReview(projectId, art.id))}>Ask for critique</Button>}
          {art.status !== "superseded" && art.status !== "approved" && <Button size="sm" variant="ghost" className="ml-auto" disabled={busy} onClick={() => run(() => transitionArtifact(projectId, art.id, "superseded"))}>Set aside</Button>}
        </div>}
      </DialogContent>
    </Dialog>
  );
}
