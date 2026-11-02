"use client";
import { useEffect, useRef, useState } from "react";
import {
  StyleProfile, StyleProfilePayload, ProjectTemplate,
  listStyleProfiles, createStyleProfile, updateStyleProfile, deleteStyleProfile,
  listOrgTemplates, listGlobalTemplates, createProjectTemplate, deleteProjectTemplate,
} from "@/lib/api";
import { Pencil, Plus, Trash2, X } from "lucide-react";

const FONT_OPTIONS = ["Georgia", "Times New Roman", "Arial", "Helvetica"];
const GRID_OPTIONS = ["12-column", "8-column", "6-column"];
const TYPE_OPTIONS = [
  { value: "hotel", label: "Hotel Branding" },
  { value: "retail", label: "Retail Branding" },
  { value: "place", label: "Place Branding" },
];
const emptyStyle: StyleProfilePayload = { name: "", font: "Georgia", accent: "#1a1a1a", grid: "12-column", margin: 48 };
const emptyTemplate = { name: "", project_type: "hotel", workflow_steps: "", brief_template: "" };

function stepCount(t: ProjectTemplate): number {
  const raw = t.workflow_steps_json;
  const steps = Array.isArray(raw) ? raw : (() => { try { return JSON.parse(raw || "[]"); } catch { return []; } })();
  return Array.isArray(steps) ? steps.length : 0;
}

export function StudioDefaults({ orgId, orgName, canManage }: { orgId: number; orgName: string; canManage: boolean }) {
  const [styles, setStyles] = useState<StyleProfile[]>([]);
  const [stylesLoading, setStylesLoading] = useState(true);
  const [stylesError, setStylesError] = useState("");
  const [templates, setTemplates] = useState<ProjectTemplate[]>([]);
  const [globalTemplates, setGlobalTemplates] = useState<ProjectTemplate[]>([]);
  const [templatesLoading, setTemplatesLoading] = useState(true);
  const [templatesError, setTemplatesError] = useState("");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [styleDraft, setStyleDraft] = useState<StyleProfilePayload>({ ...emptyStyle });
  const [editingStyle, setEditingStyle] = useState<number | null>(null);
  const [showStyleForm, setShowStyleForm] = useState(false);
  const [styleBusy, setStyleBusy] = useState("");
  const [styleError, setStyleError] = useState("");
  const [styleNotice, setStyleNotice] = useState("");
  const [confirmStyleDelete, setConfirmStyleDelete] = useState<number | null>(null);
  const stylePending = useRef(false);
  const [templateDraft, setTemplateDraft] = useState({ ...emptyTemplate });
  const [showTemplateForm, setShowTemplateForm] = useState(false);
  const [templateBusy, setTemplateBusy] = useState("");
  const [templateError, setTemplateError] = useState("");
  const [templateNotice, setTemplateNotice] = useState("");
  const [confirmTemplateDelete, setConfirmTemplateDelete] = useState<number | null>(null);
  const templatePending = useRef(false);

  useEffect(() => {
    let cancelled = false;
    setStylesLoading(true); setTemplatesLoading(true); setStylesError(""); setTemplatesError("");
    listStyleProfiles(orgId)
      .then(loaded => { if (!cancelled) setStyles(loaded); })
      .catch(err => { if (!cancelled) setStylesError(err instanceof Error ? err.message : "Could not load style profiles."); })
      .finally(() => { if (!cancelled) setStylesLoading(false); });
    Promise.all([listOrgTemplates(orgId), listGlobalTemplates()])
      .then(([orgT, globalT]) => {
        if (cancelled) return;
        setTemplates(orgT);
        setGlobalTemplates(globalT.filter(t => !orgT.some(o => o.id === t.id)));
      })
      .catch(err => { if (!cancelled) setTemplatesError(err instanceof Error ? err.message : "Could not load templates."); })
      .finally(() => { if (!cancelled) setTemplatesLoading(false); });
    return () => { cancelled = true; };
  }, [orgId, loadAttempt]);

  async function saveStyle(e: React.FormEvent) {
    e.preventDefault();
    if (stylePending.current || !styleDraft.name.trim()) return;
    stylePending.current = true;
    setStyleBusy("save"); setStyleError(""); setStyleNotice("");
    const payload = { ...styleDraft, name: styleDraft.name.trim() };
    try {
      const saved = editingStyle
        ? await updateStyleProfile(editingStyle, payload)
        : await createStyleProfile(orgId, payload);
      setStyles(previous => editingStyle ? previous.map(s => s.id === editingStyle ? saved : s) : [...previous, saved]);
      setStyleNotice(editingStyle ? "Style profile updated." : "Style profile created.");
      setShowStyleForm(false); setEditingStyle(null); setStyleDraft({ ...emptyStyle });
    } catch (err) {
      setStyleError(err instanceof Error ? err.message : "Could not save the style profile. Please try again.");
    } finally {
      stylePending.current = false; setStyleBusy("");
    }
  }

  async function removeStyle(id: number) {
    if (confirmStyleDelete !== id) { setConfirmStyleDelete(id); return; }
    if (stylePending.current) return;
    stylePending.current = true;
    setStyleBusy(`delete:${id}`); setStyleError(""); setStyleNotice("");
    try {
      await deleteStyleProfile(id);
      setStyles(previous => previous.filter(s => s.id !== id));
      setStyleNotice("Style profile deleted.");
    } catch (err) {
      setStyleError(err instanceof Error ? err.message : "Could not delete the style profile. Please try again.");
    } finally {
      stylePending.current = false; setStyleBusy(""); setConfirmStyleDelete(null);
    }
  }

  function startEditStyle(style: StyleProfile) {
    setEditingStyle(style.id);
    setStyleDraft({ name: style.name, font: style.font, accent: style.accent, grid: style.grid, margin: style.margin });
    setShowStyleForm(true); setStyleError(""); setStyleNotice("");
  }

  async function saveTemplate(e: React.FormEvent) {
    e.preventDefault();
    if (templatePending.current || !templateDraft.name.trim()) return;
    let workflowSteps: Record<string, unknown>[] = [];
    let briefTemplate: Record<string, unknown> = {};
    try {
      if (templateDraft.workflow_steps.trim()) workflowSteps = JSON.parse(templateDraft.workflow_steps);
      if (templateDraft.brief_template.trim()) briefTemplate = JSON.parse(templateDraft.brief_template);
    } catch {
      setTemplateError("Workflow steps and brief defaults must be valid JSON.");
      return;
    }
    if (!Array.isArray(workflowSteps)) { setTemplateError("Workflow steps must be a JSON array."); return; }
    if (typeof briefTemplate !== "object" || Array.isArray(briefTemplate)) { setTemplateError("Brief defaults must be a JSON object."); return; }
    templatePending.current = true;
    setTemplateBusy("save"); setTemplateError(""); setTemplateNotice("");
    try {
      const saved = await createProjectTemplate(orgId, { name: templateDraft.name.trim(), project_type: templateDraft.project_type, workflow_steps: workflowSteps, brief_template: briefTemplate });
      setTemplates(previous => [...previous, saved]);
      setTemplateNotice("Template created. You can pick it when starting a new project.");
      setShowTemplateForm(false); setTemplateDraft({ ...emptyTemplate });
    } catch (err) {
      setTemplateError(err instanceof Error ? err.message : "Could not save the template. Please try again.");
    } finally {
      templatePending.current = false; setTemplateBusy("");
    }
  }

  async function removeTemplate(id: number) {
    if (confirmTemplateDelete !== id) { setConfirmTemplateDelete(id); return; }
    if (templatePending.current) return;
    templatePending.current = true;
    setTemplateBusy(`delete:${id}`); setTemplateError(""); setTemplateNotice("");
    try {
      await deleteProjectTemplate(id);
      setTemplates(previous => previous.filter(t => t.id !== id));
      setTemplateNotice("Template deleted.");
    } catch (err) {
      setTemplateError(err instanceof Error ? err.message : "Could not delete the template. Please try again.");
    } finally {
      templatePending.current = false; setTemplateBusy(""); setConfirmTemplateDelete(null);
    }
  }

  return (
    <>
      <section aria-labelledby="styles-title" className="studio-card mt-10 p-6 sm:p-8">
        <h2 id="styles-title" className="text-xl font-medium">Deck style profiles</h2>
        <p className="mt-2 text-sm text-muted">Reusable type, accent, and layout defaults for generated decks in {orgName}.</p>
        {stylesLoading && <p role="status" className="mt-3 text-sm text-muted">Loading style profiles…</p>}
        {stylesError && <p role="alert" className="mt-3 text-sm text-red-700">{stylesError} <button className="underline" disabled={stylePending.current} onClick={() => setLoadAttempt(v => v + 1)}>Retry</button></p>}
        {!stylesLoading && !stylesError && (
          <div className="mt-4 space-y-2">
            {styles.length === 0 && !showStyleForm && <p className="text-sm text-muted">No style profiles yet. Create one to set deck defaults for {orgName}.</p>}
            {styles.map(style => (
              <article key={style.id} aria-label={style.name} className="flex items-center justify-between gap-3 rounded-lg border border-line p-3">
                <div className="flex min-w-0 items-center gap-3">
                  <span aria-hidden="true" className="h-6 w-6 shrink-0 rounded-full border border-line" style={{ background: style.accent }} />
                  <div className="min-w-0">
                    <div className="break-words text-sm font-medium">{style.name}</div>
                    <div className="text-xs text-muted">{style.font} · {style.accent} · {style.grid} · {style.margin}px margin</div>
                  </div>
                </div>
                {canManage && (
                  <div className="flex shrink-0 gap-2">
                    <button aria-label={`Edit ${style.name}`} className="studio-button-secondary p-1.5" onClick={() => startEditStyle(style)} disabled={!!styleBusy}><Pencil size={14} aria-hidden="true" /></button>
                    <button aria-label={`Delete ${style.name}`} className={`p-1.5 ${confirmStyleDelete === style.id ? "bg-red-50 text-red-700 rounded-md" : "studio-button-secondary"}`} onClick={() => void removeStyle(style.id)} disabled={!!styleBusy}>{styleBusy === `delete:${style.id}` ? "…" : confirmStyleDelete === style.id ? "Sure?" : <Trash2 size={14} aria-hidden="true" />}</button>
                  </div>
                )}
              </article>
            ))}
            {styleError && <p role="alert" className="text-sm text-red-700">{styleError}</p>}
            {styleNotice && <p role="status" className="text-sm text-emerald-700">{styleNotice}</p>}
            {!canManage && styles.length > 0 && <p className="text-xs text-muted">Your role can view style profiles. Owners and admins can change them.</p>}
          </div>
        )}
        {canManage && !stylesError && (
          showStyleForm ? (
            <form onSubmit={saveStyle} className="mt-4 rounded-lg border border-line p-4" aria-busy={styleBusy === "save"}>
              <h3 className="mb-3 text-sm font-medium">{editingStyle ? "Edit style profile" : "New style profile"}</h3>
              <fieldset disabled={!!styleBusy} className="grid gap-3 sm:grid-cols-2">
                <div className="sm:col-span-2"><label htmlFor="style-name" className="label">Name</label><input id="style-name" className="input mt-1" required maxLength={80} autoFocus placeholder="e.g. Editorial warm" value={styleDraft.name} onChange={e => setStyleDraft({ ...styleDraft, name: e.target.value })} /></div>
                <div><label htmlFor="style-font" className="label">Display font</label><select id="style-font" className="input mt-1" value={styleDraft.font} onChange={e => setStyleDraft({ ...styleDraft, font: e.target.value })}>{FONT_OPTIONS.map(f => <option key={f} value={f}>{f}</option>)}</select></div>
                <div><label htmlFor="style-accent" className="label">Accent color</label><input id="style-accent" type="color" className="input mt-1 h-10 p-1" value={styleDraft.accent} onChange={e => setStyleDraft({ ...styleDraft, accent: e.target.value })} /></div>
                <div><label htmlFor="style-grid" className="label">Grid</label><select id="style-grid" className="input mt-1" value={styleDraft.grid} onChange={e => setStyleDraft({ ...styleDraft, grid: e.target.value })}>{GRID_OPTIONS.map(g => <option key={g} value={g}>{g}</option>)}</select></div>
                <div><label htmlFor="style-margin" className="label">Margin (px)</label><input id="style-margin" type="number" min={0} max={200} className="input mt-1" value={styleDraft.margin} onChange={e => setStyleDraft({ ...styleDraft, margin: Number(e.target.value) || 0 })} /></div>
              </fieldset>
              <div className="mt-4 flex gap-3">
                <button className="studio-button text-sm" disabled={!!styleBusy}>{styleBusy === "save" ? "Saving…" : editingStyle ? "Save changes" : "Create profile"}</button>
                <button type="button" className="studio-button-secondary text-sm" disabled={!!styleBusy} onClick={() => { setShowStyleForm(false); setEditingStyle(null); setStyleDraft({ ...emptyStyle }); setStyleError(""); }}><X size={14} aria-hidden="true" />Cancel</button>
              </div>
            </form>
          ) : <button className="mt-4 flex items-center gap-1.5 text-sm font-medium text-accent underline underline-offset-4" onClick={() => { setEditingStyle(null); setStyleDraft({ ...emptyStyle }); setShowStyleForm(true); }}><Plus size={14} aria-hidden="true" />New style profile</button>
        )}
      </section>

      <section aria-labelledby="templates-title" className="studio-card mt-10 p-6 sm:p-8">
        <h2 id="templates-title" className="text-xl font-medium">Project templates</h2>
        <p className="mt-2 text-sm text-muted">Reusable workflow and brief starting points for new projects in {orgName}.</p>
        {templatesLoading && <p role="status" className="mt-3 text-sm text-muted">Loading templates…</p>}
        {templatesError && <p role="alert" className="mt-3 text-sm text-red-700">{templatesError} <button className="underline" disabled={templatePending.current} onClick={() => setLoadAttempt(v => v + 1)}>Retry</button></p>}
        {!templatesLoading && !templatesError && (
          <div className="mt-4 space-y-2">
            {globalTemplates.length > 0 && <p className="label mt-1">Built-in</p>}
            {globalTemplates.map(t => (
              <article key={t.id} aria-label={t.name} className="flex items-center justify-between gap-3 rounded-lg border border-line p-3">
                <div className="min-w-0"><div className="break-words text-sm font-medium">{t.name}</div><div className="text-xs capitalize text-muted">{t.project_type} · {stepCount(t)} steps</div></div>
              </article>
            ))}
            <p className="label mt-3">{orgName}</p>
            {templates.length === 0 && !showTemplateForm && <p className="text-sm text-muted">No studio templates yet. Create one to give new projects a running start.</p>}
            {templates.map(t => (
              <article key={t.id} aria-label={t.name} className="flex items-center justify-between gap-3 rounded-lg border border-line p-3">
                <div className="min-w-0"><div className="break-words text-sm font-medium">{t.name}</div><div className="text-xs capitalize text-muted">{t.project_type} · {stepCount(t)} steps</div></div>
                {canManage && (
                  <button aria-label={`Delete ${t.name}`} className={`shrink-0 p-1.5 ${confirmTemplateDelete === t.id ? "rounded-md bg-red-50 text-red-700" : "studio-button-secondary"}`} onClick={() => void removeTemplate(t.id)} disabled={!!templateBusy}>{templateBusy === `delete:${t.id}` ? "…" : confirmTemplateDelete === t.id ? "Sure?" : <Trash2 size={14} aria-hidden="true" />}</button>
                )}
              </article>
            ))}
            {templateError && <p role="alert" className="text-sm text-red-700">{templateError}</p>}
            {templateNotice && <p role="status" className="text-sm text-emerald-700">{templateNotice}</p>}
            {!canManage && templates.length > 0 && <p className="text-xs text-muted">Your role can view templates. Owners and admins can change them.</p>}
          </div>
        )}
        {canManage && !templatesError && (
          showTemplateForm ? (
            <form onSubmit={saveTemplate} className="mt-4 rounded-lg border border-line p-4" aria-busy={templateBusy === "save"}>
              <h3 className="mb-3 text-sm font-medium">New template</h3>
              <fieldset disabled={!!templateBusy} className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div><label htmlFor="template-name" className="label">Name</label><input id="template-name" className="input mt-1" required maxLength={80} autoFocus placeholder="e.g. Boutique hotel sprint" value={templateDraft.name} onChange={e => setTemplateDraft({ ...templateDraft, name: e.target.value })} /></div>
                  <div><label htmlFor="template-type" className="label">Project type</label><select id="template-type" className="input mt-1" value={templateDraft.project_type} onChange={e => setTemplateDraft({ ...templateDraft, project_type: e.target.value })}>{TYPE_OPTIONS.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}</select></div>
                </div>
                <div><label htmlFor="template-steps" className="label">Workflow steps (JSON array, optional)</label><textarea id="template-steps" className="input mt-1 font-mono text-xs" rows={3} placeholder='[{"step_key":"intake","label":"Project Intake"}]' value={templateDraft.workflow_steps} onChange={e => setTemplateDraft({ ...templateDraft, workflow_steps: e.target.value })} /><p className="mt-1 text-xs text-muted">Leave empty to keep the default workflow.</p></div>
                <div><label htmlFor="template-brief" className="label">Brief defaults (JSON object, optional)</label><textarea id="template-brief" className="input mt-1 font-mono text-xs" rows={2} placeholder='{"market":"Singapore"}' value={templateDraft.brief_template} onChange={e => setTemplateDraft({ ...templateDraft, brief_template: e.target.value })} /></div>
              </fieldset>
              <div className="mt-4 flex gap-3">
                <button className="studio-button text-sm" disabled={!!templateBusy}>{templateBusy === "save" ? "Saving…" : "Create template"}</button>
                <button type="button" className="studio-button-secondary text-sm" disabled={!!templateBusy} onClick={() => { setShowTemplateForm(false); setTemplateDraft({ ...emptyTemplate }); setTemplateError(""); }}><X size={14} aria-hidden="true" />Cancel</button>
              </div>
            </form>
          ) : <button className="mt-4 flex items-center gap-1.5 text-sm font-medium text-accent underline underline-offset-4" onClick={() => setShowTemplateForm(true)}><Plus size={14} aria-hidden="true" />New template</button>
        )}
      </section>
    </>
  );
}
