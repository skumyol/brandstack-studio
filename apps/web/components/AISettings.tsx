"use client";
import { humanize } from "@/lib/utils";
import { useEffect, useRef, useState } from "react";
import {
  PromptTemplateOut, UsageStats, UsageRecord,
  listPromptTemplates, createPromptTemplate, updatePromptTemplate, deletePromptTemplate,
  getUsageStats, listUsageRecords,
} from "@/lib/api";
import { ChevronDown, Plus, Trash2, X } from "lucide-react";

const STEP_KEYS: [string, string][] = [
  ["intake", "Project Intake"], ["context_analysis", "Context / Site Reading"], ["audience", "Audience & Persona Logic"],
  ["brand_opportunity", "Brand Opportunity"], ["positioning", "Positioning Routes"], ["brand_story", "Brand Story"],
  ["pillars", "Brand Pillars"], ["naming", "Naming / Tagline"], ["experience_blueprint", "Guest Experience Blueprint"],
  ["design_sensory_cues", "Design & Sensory Cues"], ["visual_identity_brief", "Visual Identity Brief"],
  ["deck_outline", "Deck Structure"], ["critique", "Critique"], ["client_review", "Client Review"],
  ["client_email", "Client Email"], ["final_handover", "Final Handover"],
];
const keyLabel = (key: string) => STEP_KEYS.find(([k]) => k === key)?.[1] || key;

function groupByKey(rows: PromptTemplateOut[]): [string, PromptTemplateOut[]][] {
  const groups = new Map<string, PromptTemplateOut[]>();
  for (const row of rows) groups.set(row.key, [...(groups.get(row.key) || []), row]);
  return [...groups.entries()];
}

export function AISettings() {
  const [templates, setTemplates] = useState<PromptTemplateOut[]>([]);
  const [templatesLoading, setTemplatesLoading] = useState(true);
  const [templatesError, setTemplatesError] = useState("");
  const [templatesAttempt, setTemplatesAttempt] = useState(0);
  const [expandedKeys, setExpandedKeys] = useState<Set<string>>(new Set());
  const [showForm, setShowForm] = useState(false);
  const [draft, setDraft] = useState({ name: "", key: "intake", content: "" });
  const [busy, setBusy] = useState("");
  const [formError, setFormError] = useState("");
  const [notice, setNotice] = useState("");
  const [confirmDelete, setConfirmDelete] = useState<number | null>(null);
  const pending = useRef(false);
  const [days, setDays] = useState(30);
  const [stats, setStats] = useState<UsageStats | null>(null);
  const [records, setRecords] = useState<UsageRecord[]>([]);
  const [usageLoading, setUsageLoading] = useState(true);
  const [usageError, setUsageError] = useState("");
  const [usageAttempt, setUsageAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setTemplatesLoading(true); setTemplatesError("");
    listPromptTemplates()
      .then(loaded => { if (!cancelled) setTemplates(loaded); })
      .catch(err => { if (!cancelled) setTemplatesError(err instanceof Error ? err.message : "Could not load prompt overrides."); })
      .finally(() => { if (!cancelled) setTemplatesLoading(false); });
    return () => { cancelled = true; };
  }, [templatesAttempt]);

  useEffect(() => {
    let cancelled = false;
    setUsageLoading(true); setUsageError("");
    Promise.all([getUsageStats(days), listUsageRecords(10)])
      .then(([s, r]) => {
        if (cancelled) return;
        // Normalise partial payloads so the usage card never crashes the settings page.
        setStats({
          total_requests: s?.total_requests ?? 0, total_input_tokens: s?.total_input_tokens ?? 0,
          total_output_tokens: s?.total_output_tokens ?? 0, total_cost_estimate: s?.total_cost_estimate ?? 0,
          by_provider: s?.by_provider ?? {}, by_model: s?.by_model ?? {}, by_day: s?.by_day ?? {},
        });
        setRecords(Array.isArray(r) ? r : []);
      })
      .catch(err => { if (!cancelled) setUsageError(err instanceof Error ? err.message : "Could not load usage."); })
      .finally(() => { if (!cancelled) setUsageLoading(false); });
    return () => { cancelled = true; };
  }, [days, usageAttempt]);

  async function saveOverride(e: React.FormEvent) {
    e.preventDefault();
    if (pending.current || !draft.name.trim() || !draft.content.trim()) return;
    pending.current = true;
    setBusy("save"); setFormError(""); setNotice("");
    try {
      const saved = await createPromptTemplate(draft.name.trim(), draft.key, draft.content);
      setTemplates(previous => [...previous.map(t => t.key === saved.key ? { ...t, is_active: false } : t), saved]);
      setShowForm(false); setDraft({ name: "", key: "intake", content: "" });
      setNotice(`Saved as the active v${saved.version} prompt for ${keyLabel(saved.key)}.`);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Could not save the prompt override. Try again.");
    } finally {
      pending.current = false; setBusy("");
    }
  }

  async function toggleActive(t: PromptTemplateOut) {
    if (pending.current) return;
    pending.current = true;
    setBusy(`toggle:${t.id}`); setFormError(""); setNotice("");
    try {
      const saved = await updatePromptTemplate(t.id, { is_active: !t.is_active });
      setTemplates(previous => previous.map(row => row.key === saved.key ? { ...row, is_active: row.id === saved.id ? saved.is_active : false } : row));
      setNotice(saved.is_active ? `v${saved.version} is now the active prompt for ${keyLabel(saved.key)}.` : `v${saved.version} deactivated.`);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Could not update the prompt override. Try again.");
    } finally {
      pending.current = false; setBusy("");
    }
  }

  async function removeTemplate(t: PromptTemplateOut) {
    if (confirmDelete !== t.id) { setConfirmDelete(t.id); return; }
    if (pending.current) return;
    pending.current = true;
    setBusy(`delete:${t.id}`); setFormError(""); setNotice("");
    try {
      await deletePromptTemplate(t.id);
      setTemplates(previous => previous.filter(row => row.id !== t.id));
      setNotice("Prompt override deleted.");
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Could not delete the prompt override. Try again.");
    } finally {
      pending.current = false; setBusy(""); setConfirmDelete(null);
    }
  }

  function toggleExpanded(key: string) {
    setExpandedKeys(previous => { const next = new Set(previous); if (next.has(key)) next.delete(key); else next.add(key); return next; });
  }

  const providerRows = stats ? Object.entries(stats.by_provider) : [];
  const maxCost = Math.max(0.000001, ...providerRows.map(([, v]) => v.cost_estimate || 0));

  return (
    <>
      <section aria-labelledby="prompt-overrides-title" className="studio-card mt-10 p-6 sm:p-8">
        <h2 id="prompt-overrides-title" className="text-xl font-medium">Prompt overrides</h2>
        <p className="mt-2 text-sm text-muted">Your own versions of the step prompts. The AI follows the active version at that step.</p>
        {templatesLoading && <p role="status" className="mt-3 text-sm text-muted">Loading prompt overrides…</p>}
        {templatesError && <p role="alert" className="mt-3 text-sm text-red-700">{templatesError} <button className="underline" onClick={() => setTemplatesAttempt(value => value + 1)}>Retry loading prompt overrides</button></p>}
        {!templatesLoading && !templatesError && (
          <div className="mt-4 space-y-2">
            {templates.length === 0 && !showForm && <p className="text-sm text-muted">No overrides yet. Each step uses the built-in prompt until you add one.</p>}
            {groupByKey(templates).map(([key, rows]) => {
              const active = rows.find(r => r.is_active);
              const expanded = expandedKeys.has(key);
              return (
                <article key={key} aria-label={`${keyLabel(key)} prompt override`} className="rounded-lg border border-line p-3">
                  <button className="flex w-full items-center justify-between gap-3 text-left" onClick={() => toggleExpanded(key)} aria-expanded={expanded}>
                    <span className="min-w-0"><span className="text-sm font-medium">{keyLabel(key)}</span><span className="ml-2 text-xs text-muted">{active ? `v${active.version} active` : "no active version"}</span></span>
                    <ChevronDown aria-hidden="true" className={`h-4 w-4 shrink-0 text-muted transition-transform ${expanded ? "rotate-180" : ""}`} />
                  </button>
                  {expanded && (
                    <div className="mt-2 space-y-1 border-t border-line pt-2">
                      {rows.map(row => (
                        <div key={row.id} className="flex items-center gap-2 rounded bg-stonepanel/50 px-2 py-1.5">
                          <span className="text-xs font-medium">v{row.version}</span>
                          <span className={`rounded-full px-1.5 py-0.5 text-xs ${row.is_active ? "bg-ink text-paper" : "bg-white text-muted"}`}>{row.is_active ? "Active" : "Inactive"}</span>
                          <span className="min-w-0 flex-1 truncate text-xs text-muted">{row.name} · {new Date(row.created_at).toLocaleDateString()}</span>
                          <button className="text-xs text-accent underline" disabled={!!busy} onClick={() => void toggleActive(row)}>{busy === `toggle:${row.id}` ? "…" : row.is_active ? "Deactivate" : "Make active"}</button>
                          <button aria-label={`Delete v${row.version} of ${keyLabel(row.key)}`} className={`p-1 text-xs ${confirmDelete === row.id ? "rounded bg-red-50 text-red-700" : "text-muted hover:text-ink"}`} disabled={!!busy} onClick={() => void removeTemplate(row)}>{busy === `delete:${row.id}` ? "…" : confirmDelete === row.id ? "Sure?" : <Trash2 size={12} aria-hidden="true" />}</button>
                        </div>
                      ))}
                    </div>
                  )}
                </article>
              );
            })}
            {formError && <p role="alert" className="text-sm text-red-700">{formError}</p>}
            {notice && <p role="status" className="text-sm text-emerald-700">{notice}</p>}
          </div>
        )}
        {showForm ? (
          <form onSubmit={saveOverride} className="mt-4 rounded-lg border border-line p-4" aria-busy={busy === "save"}>
            <h3 className="mb-3 text-sm font-medium">New prompt override</h3>
            <fieldset disabled={!!busy} className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <div><label htmlFor="prompt-name" className="label">Name</label><input id="prompt-name" className="input mt-1" required maxLength={100} autoFocus placeholder="e.g. Sharper positioning questions" value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })} /></div>
                <div><label htmlFor="prompt-key" className="label">Workflow step</label><select id="prompt-key" className="input mt-1" value={draft.key} onChange={e => setDraft({ ...draft, key: e.target.value })}>{STEP_KEYS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
              </div>
              <div><label htmlFor="prompt-content" className="label">Prompt text</label><textarea id="prompt-content" className="input mt-1" required rows={4} placeholder="The instructions the AI follows at this step…" value={draft.content} onChange={e => setDraft({ ...draft, content: e.target.value })} /><p className="mt-1 text-xs text-muted">Saving creates a new active version for this step.</p></div>
            </fieldset>
            <div className="mt-4 flex gap-3">
              <button className="studio-button text-sm" disabled={!!busy}>{busy === "save" ? "Saving…" : "Save override"}</button>
              <button type="button" className="studio-button-secondary text-sm" disabled={!!busy} onClick={() => { setShowForm(false); setFormError(""); }}><X size={14} aria-hidden="true" />Cancel</button>
            </div>
          </form>
        ) : <button className="mt-4 flex items-center gap-1.5 text-sm font-medium text-accent underline underline-offset-4" onClick={() => setShowForm(true)}><Plus size={14} aria-hidden="true" />New prompt override</button>}
      </section>

      <section aria-labelledby="usage-title" className="studio-card mt-10 p-6 sm:p-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="usage-title" className="text-xl font-medium">AI usage</h2>
            <p className="mt-2 text-sm text-muted">Token and cost estimates across your projects.</p>
          </div>
          <div className="flex gap-1 rounded-md border border-line p-0.5" role="group" aria-label="Usage period">
            {[7, 30, 90].map(d => <button key={d} className={`rounded px-2.5 py-1 text-xs font-medium ${days === d ? "bg-ink text-paper" : "text-muted hover:text-ink"}`} aria-pressed={days === d} onClick={() => setDays(d)}>{d}d</button>)}
          </div>
        </div>
        {usageLoading && <p role="status" className="mt-4 text-sm text-muted">Loading usage…</p>}
        {usageError && <p role="alert" className="mt-4 text-sm text-red-700">{usageError} <button className="underline" onClick={() => setUsageAttempt(v => v + 1)}>Retry</button></p>}
        {!usageLoading && !usageError && stats && (
          <>
            {stats.total_requests === 0 ? <p className="mt-4 text-sm text-muted">No AI usage in this period. Requests appear here after your first generation.</p> : (
              <>
                <dl className="mt-5 grid grid-cols-2 gap-y-4 sm:grid-cols-4">
                  {[
                    { label: "Requests", value: stats.total_requests.toLocaleString() },
                    { label: "Input tokens", value: stats.total_input_tokens.toLocaleString() },
                    { label: "Output tokens", value: stats.total_output_tokens.toLocaleString() },
                    { label: "Estimated cost", value: `$${stats.total_cost_estimate.toFixed(2)}` },
                  ].map(item => <div key={item.label} className="border-l border-line pl-4 first:border-l-0 first:pl-0"><dt className="text-xs text-muted">{item.label}</dt><dd className="mt-1 text-2xl font-medium tabular-nums">{item.value}</dd></div>)}
                </dl>
                {providerRows.length > 0 && (
                  <div className="mt-6">
                    <h3 className="label mb-2">By provider</h3>
                    <div className="space-y-1.5">
                      {providerRows.map(([provider, v]) => (
                        <div key={provider} className="flex items-center gap-3">
                          <span className="w-28 truncate text-xs text-muted">{provider}</span>
                          <div className="h-1.5 flex-1 rounded-full bg-stonepanel"><div className="h-full rounded-full bg-accent" style={{ width: `${Math.round(((v.cost_estimate || 0) / maxCost) * 100)}%` }} /></div>
                          <span className="w-20 text-right text-xs tabular-nums">${(v.cost_estimate || 0).toFixed(2)}</span>
                          <span className="w-16 text-right text-xs text-muted">{v.requests || 0} req</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}
            {records.length > 0 && (
              <div className="mt-6">
                <h3 className="label mb-2">Recent requests</h3>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead><tr className="border-b border-line text-muted"><th className="py-1.5 pr-3 font-medium">When</th><th className="py-1.5 pr-3 font-medium">Agent</th><th className="py-1.5 pr-3 font-medium">Model</th><th className="py-1.5 pr-3 font-medium">Step</th><th className="py-1.5 pr-3 text-right font-medium">Tokens</th><th className="py-1.5 text-right font-medium">Cost</th></tr></thead>
                    <tbody>
                      {records.map(r => (
                        <tr key={r.id} className="border-b border-line/60">
                          <td className="py-1.5 pr-3 text-muted">{new Date(r.created_at).toLocaleDateString()}</td>
                          <td className="py-1.5 pr-3">{r.agent || "—"}</td>
                          <td className="max-w-[140px] truncate py-1.5 pr-3 text-muted">{r.model}</td>
                          <td className="py-1.5 pr-3 capitalize text-muted">{humanize(r.workflow_step) || "—"}</td>
                          <td className="py-1.5 pr-3 text-right tabular-nums">{(r.input_tokens + r.output_tokens).toLocaleString()}</td>
                          <td className="py-1.5 text-right tabular-nums">${(r.cost_estimate || 0).toFixed(4)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        )}
      </section>
    </>
  );
}
