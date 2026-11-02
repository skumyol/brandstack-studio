"use client";
import { useEffect, useRef, useState } from "react";
import { DecisionOut, OutputDocument, listDecisions, createDecision } from "@/lib/api";
import { Plus, X } from "lucide-react";

function linkedIds(row: DecisionOut): number[] {
  if (Array.isArray(row.linked_output_ids)) return row.linked_output_ids as number[];
  try { const parsed = JSON.parse(row.linked_output_ids || "[]"); return Array.isArray(parsed) ? parsed : []; } catch { return []; }
}

export function DecisionLogPanel({ projectId, outputs, readOnly = false }: { projectId: number; outputs: OutputDocument[]; readOnly?: boolean }) {
  const [decisions, setDecisions] = useState<DecisionOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [showForm, setShowForm] = useState(false);
  const [decision, setDecision] = useState("");
  const [rationale, setRationale] = useState("");
  const [linked, setLinked] = useState<Set<number>>(new Set());
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const pending = useRef(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true); setError("");
    listDecisions(projectId)
      .then(loaded => { if (!cancelled) setDecisions(loaded); })
      .catch(err => { if (!cancelled) setError(err instanceof Error ? err.message : "Could not load decisions."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [projectId, attempt]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (pending.current || !decision.trim()) return;
    pending.current = true;
    setSaving(true); setFormError("");
    try {
      const saved = await createDecision(projectId, { decision: decision.trim(), rationale: rationale.trim(), linked_output_ids: [...linked] });
      setDecisions(previous => [saved, ...previous]);
      setDecision(""); setRationale(""); setLinked(new Set()); setShowForm(false);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Could not save the decision. Please try again.");
    } finally {
      pending.current = false; setSaving(false);
    }
  }

  function toggleLinked(id: number) {
    setLinked(previous => { const next = new Set(previous); if (next.has(id)) next.delete(id); else next.add(id); return next; });
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      {loading && <p role="status" className="p-2 text-xs text-muted">Loading decisions…</p>}
      {error && <p role="alert" className="p-2 text-xs text-red-700">{error} <button className="underline" onClick={() => setAttempt(v => v + 1)}>Retry</button></p>}
      {!loading && !error && decisions.length === 0 && !showForm && (
        <div className="rounded-lg border border-dashed border-line p-5">
          <h4 className="text-sm font-medium">No decisions yet.</h4>
          <p className="mt-2 text-xs leading-5 text-muted">Record the calls that shaped the work, with the reasoning and the outputs they touched.</p>
        </div>
      )}
      <div className="space-y-2">
        {decisions.map(row => (
          <article key={row.id} aria-label={row.decision} className="rounded-lg border border-line p-3">
            <p className="text-xs font-medium">{row.decision}</p>
            {row.rationale && <p className="mt-1 text-xs leading-5 text-muted">{row.rationale}</p>}
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-muted">
              <span>{new Date(row.created_at).toLocaleDateString()}</span>
              {linkedIds(row).map(id => {
                const output = outputs.find(o => o.id === id);
                return <span key={id} className="rounded-full bg-stonepanel px-1.5 py-0.5">{output?.title || `Output ${id}`}</span>;
              })}
            </div>
          </article>
        ))}
      </div>
      {!readOnly && (
        showForm ? (
          <form onSubmit={save} className="mt-3 rounded-lg border border-line p-3" aria-busy={saving}>
            <fieldset disabled={saving} className="space-y-2">
              <div><label htmlFor="decision-text" className="label">Decision</label><textarea id="decision-text" className="input mt-1 text-xs" required rows={2} placeholder="e.g. Position around quiet luxury, not heritage" value={decision} onChange={e => setDecision(e.target.value)} /></div>
              <div><label htmlFor="decision-rationale" className="label">Rationale (optional)</label><textarea id="decision-rationale" className="input mt-1 text-xs" rows={2} placeholder="Why this call over the alternatives" value={rationale} onChange={e => setRationale(e.target.value)} /></div>
              {outputs.length > 0 && (
                <div>
                  <p className="label">Linked outputs</p>
                  <div className="mt-1 max-h-28 space-y-1 overflow-y-auto">
                    {outputs.map(output => (
                      <label key={output.id} className="flex items-center gap-2 text-xs">
                        <input type="checkbox" checked={linked.has(output.id)} onChange={() => toggleLinked(output.id)} />
                        <span className="truncate">{output.title}</span>
                      </label>
                    ))}
                  </div>
                </div>
              )}
            </fieldset>
            {formError && <p role="alert" className="mt-2 text-xs text-red-700">{formError}</p>}
            <div className="mt-3 flex gap-2">
              <button className="studio-button text-xs" disabled={saving || !decision.trim()}>{saving ? "Saving…" : "Save decision"}</button>
              <button type="button" className="studio-button-secondary text-xs" disabled={saving} onClick={() => { setShowForm(false); setFormError(""); }}><X size={12} aria-hidden="true" />Cancel</button>
            </div>
          </form>
        ) : <button className="mt-3 flex items-center gap-1.5 text-xs font-medium text-accent underline underline-offset-4" onClick={() => setShowForm(true)}><Plus size={12} aria-hidden="true" />Log a decision</button>
      )}
    </div>
  );
}
