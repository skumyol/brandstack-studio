"use client";
import { api, listBriefVersions, restoreBriefVersion, generateBriefDraft, BriefVersionOut } from "@/lib/api";
import { useEffect, useState, useRef } from "react";
import { ChevronRight } from "lucide-react";

type BriefField = { key: string; label: string; type: "text" | "textarea"; placeholder: string };
type BriefSection = { section: string; fields: BriefField[] };

export function BriefEditor({ projectId, onSaved, standalone = false }: { projectId: number; onSaved?: () => void; standalone?: boolean }) {
  const [mode, setMode] = useState<"structured" | "markdown">("structured");
  const [sections, setSections] = useState<BriefSection[]>([]);
  const [fieldValues, setFieldValues] = useState<Record<string, string>>({});
  const [markdown, setMarkdown] = useState("");
  const [saved, setSaved] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [expanded, setExpanded] = useState(standalone);
  const [savedFields, setSavedFields] = useState<Record<string, string>>({});
  const [savedMarkdown, setSavedMarkdown] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const savingRef = useRef(false);
  const generationRef = useRef(0);
  const noticeTimers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const dirty = mode === "structured"
    ? Object.keys({ ...savedFields, ...fieldValues }).some(key => (savedFields[key] || "") !== (fieldValues[key] || ""))
    : markdown !== savedMarkdown;
  const [autoFilled, setAutoFilled] = useState(false);
  const [versions, setVersions] = useState<BriefVersionOut[]>([]);
  const [showVersions, setShowVersions] = useState(false);
  const [versionsLoading, setVersionsLoading] = useState(false);
  const [versionsError, setVersionsError] = useState("");
  const [generating, setGenerating] = useState(false);
  const [generateNotice, setGenerateNotice] = useState("");

  useEffect(() => {
    const generation = ++generationRef.current;
    setLoaded(false);
    setError("");
    setSaved(false);
    setSaving(false);
    savingRef.current = false;
    Promise.all([
      api<{ content_markdown: string; content_json: string }>(`/projects/${projectId}/brief`),
      api<{ fields: BriefSection[]; project_type: string }>(`/projects/${projectId}/brief-fields`),
    ]).then(([briefRes, fieldsRes]) => {
      if (generation !== generationRef.current) return;
      setFieldValues({});
      setSavedFields({});
      setMarkdown(briefRes.content_markdown || "");
      setSavedMarkdown(briefRes.content_markdown || "");
      setSections(fieldsRes.fields);
      let parsedJson: any = {};
      try { parsedJson = typeof briefRes.content_json === "string" ? JSON.parse(briefRes.content_json) : (briefRes.content_json || {}); } catch {}
      if (parsedJson.fields) {
        setFieldValues(parsedJson.fields);
        setSavedFields({ ...parsedJson.fields });
        setMarkdown(briefRes.content_markdown || "");
        setSavedMarkdown(briefRes.content_markdown || "");
        setMode("structured");
      } else if (briefRes.content_markdown && briefRes.content_markdown.trim()) {
        setMarkdown(briefRes.content_markdown);
        setSavedMarkdown(briefRes.content_markdown);
        setMode("markdown");
      } else {
        setMode("structured");
      }
      setLoaded(true);
    }).catch(err => {
      if (generation === generationRef.current) setError(err instanceof Error ? err.message : "Could not load the brief.");
    });
    return () => {
      generationRef.current++;
      noticeTimers.current.forEach(clearTimeout);
      noticeTimers.current = [];
    };
  }, [projectId, loadAttempt]);

  function updateField(key: string, value: string) {
    setFieldValues(prev => ({ ...prev, [key]: value }));
  }

  async function save() {
    if (savingRef.current || !dirty) return;
    savingRef.current = true;
    setSaving(true);
    setError("");
    setSaved(false);
    const generation = generationRef.current;
    const submittedFields = { ...fieldValues };
    const submittedMarkdown = markdown;
    const submittedMode = mode;
    try {
      const result = await api<{ content_markdown: string }>(`/projects/${projectId}/brief`, {
        method: "PUT",
        body: JSON.stringify(submittedMode === "structured"
          ? { content_markdown: "", content_json: { fields: submittedFields } }
          : { content_markdown: submittedMarkdown, content_json: {} }),
      });
      if (generation !== generationRef.current) return;
      if (submittedMode === "structured") {
        setSavedFields(submittedFields);
        // Update the alternate view only when it has no local edits.
        if (typeof result.content_markdown === "string") {
          setMarkdown(previous => previous === savedMarkdown ? result.content_markdown : previous);
          setSavedMarkdown(result.content_markdown);
        }
      } else {
        setSavedMarkdown(submittedMarkdown);
      }
      setSaved(true);
      noticeTimers.current.push(setTimeout(() => setSaved(false), 1600));
      onSaved?.();
    } catch (err) {
      if (generation === generationRef.current) setError(err instanceof Error ? err.message : "Could not save the brief. Try again.");
    } finally {
      if (generation === generationRef.current) {
        savingRef.current = false;
        setSaving(false);
      }
    }
  }

  async function refreshFromServer() {
    const generation = generationRef.current;
    try {
      const briefRes = await api<{ content_markdown: string; content_json: string }>(`/projects/${projectId}/brief`);
      if (generation !== generationRef.current) return;
      let parsedJson: any = {};
      try { parsedJson = typeof briefRes.content_json === "string" ? JSON.parse(briefRes.content_json) : (briefRes.content_json || {}); } catch {}
      if (parsedJson.fields) {
        const newFields = parsedJson.fields as Record<string, string>;
        // Merge server updates only into values the user has not changed.
        setFieldValues(prev => {
          const merged = { ...prev };
          for (const [key, val] of Object.entries(newFields)) {
            if ((prev[key] || "") === (savedFields[key] || "")) merged[key] = val;
          }
          return merged;
        });
        setSavedFields({ ...newFields });
        setAutoFilled(true);
        noticeTimers.current.push(setTimeout(() => setAutoFilled(false), 2000));
      }
    } catch (e) {
      // ignore refresh errors
    }
  }

  function applyBriefContent(contentMarkdown: string, contentJson: unknown) {
    let parsedJson: any = {};
    try { parsedJson = typeof contentJson === "string" ? JSON.parse(contentJson) : (contentJson || {}); } catch {}
    if (parsedJson.fields) {
      setFieldValues(parsedJson.fields);
      setSavedFields({ ...parsedJson.fields });
      setMode("structured");
    } else {
      setFieldValues({});
      setSavedFields({});
      setMode("markdown");
    }
    setMarkdown(contentMarkdown || "");
    setSavedMarkdown(contentMarkdown || "");
  }

  async function loadVersions() {
    setVersionsLoading(true);
    setVersionsError("");
    try {
      setVersions(await listBriefVersions(projectId));
    } catch (err) {
      setVersionsError(err instanceof Error ? err.message : "Could not load brief versions.");
    } finally {
      setVersionsLoading(false);
    }
  }

  function toggleVersions() {
    if (showVersions) { setShowVersions(false); return; }
    setShowVersions(true);
    void loadVersions();
  }

  async function restoreVersion(version: number) {
    if (savingRef.current) return;
    const generation = generationRef.current;
    setError("");
    try {
      const restored = await restoreBriefVersion(projectId, version);
      if (generation !== generationRef.current) return;
      applyBriefContent(restored.content_markdown, restored.content_json);
      setSaved(true);
      noticeTimers.current.push(setTimeout(() => setSaved(false), 1600));
      void loadVersions();
    } catch (err) {
      if (generation === generationRef.current) setError(err instanceof Error ? err.message : "Could not restore this version. Try again.");
    }
  }

  async function draftFromConversations() {
    if (savingRef.current) return;
    savingRef.current = true;
    const generation = generationRef.current;
    setGenerating(true);
    setError("");
    setGenerateNotice("");
    try {
      const res = await generateBriefDraft(projectId);
      if (generation !== generationRef.current) return;
      const generated = res.generated || {};
      const merged = { ...fieldValues };
      let count = 0;
      for (const [key, value] of Object.entries(generated)) {
        if ((fieldValues[key] || "") === (savedFields[key] || "") && merged[key] !== value) { merged[key] = value; count++; }
      }
      setFieldValues(merged);
      setGenerateNotice(`AI filled ${count} field${count === 1 ? "" : "s"} from your conversations. Review and save when ready.`);
    } catch (err) {
      if (generation === generationRef.current) setError(err instanceof Error ? err.message : "Could not draft the brief. Try again.");
    } finally {
      if (generation === generationRef.current) {
        savingRef.current = false;
        setGenerating(false);
      }
    }
  }

  // Listen for brief_updated events from chat stream (auto-extraction at intake step)
  useEffect(() => {
    function handleBriefUpdated() {
      refreshFromServer();
    }
    window.addEventListener("brief_updated", handleBriefUpdated);
    return () => window.removeEventListener("brief_updated", handleBriefUpdated);
  }, [projectId, savedFields]);

  const filledCount = Object.values(fieldValues).filter(v => v && v.trim()).length;
  const totalFields = sections.reduce((acc, s) => acc + s.fields.length, 0);
  const markdownWords = markdown.trim() ? markdown.trim().split(/\s+/).length : 0;

  if (!loaded) return (
    <div className="shrink-0 border-b border-line bg-white/35 px-4 py-2">
      <div className="label">Project brief</div>
      {error && <div role="alert" className="mt-1 text-xs text-red-700">{error} <button className="underline" onClick={() => setLoadAttempt(value => value + 1)}>Retry</button></div>}
    </div>
  );

  return (
    <div className="shrink-0 border-b border-line bg-white/35">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <button
          className="flex items-center gap-2 text-sm font-medium hover:opacity-70 transition"
          onClick={() => setExpanded(!expanded)}
          aria-expanded={expanded}
          aria-controls="brief-editor-panel"
        >
          <ChevronRight aria-hidden="true" className={`h-3 w-3 text-muted transition-transform ${expanded ? "rotate-90" : ""}`} />
          Project brief
          {mode === "markdown" ? (
            <span className="text-xs text-muted">
              {markdownWords ? `Written brief · ${markdownWords.toLocaleString()} words` : "Empty"}
            </span>
          ) : totalFields > 0 && (
            <span className="text-xs text-muted">
              {filledCount}/{totalFields} filled
            </span>
          )}
          {dirty && (
            <span className="text-xs font-medium text-amber-600">unsaved</span>
          )}
        </button>
        <div className="flex flex-wrap items-center gap-2">
          {expanded && (
            <div className="flex rounded-md border border-line bg-white/60 p-0.5">
              <button
                className={`rounded px-2 py-0.5 text-xs font-medium transition ${mode === "structured" ? "bg-ink text-paper" : "text-muted hover:text-ink"}`}
                disabled={saving} onClick={() => setMode("structured")}
              >Form</button>
              <button
                className={`rounded px-2 py-0.5 text-xs font-medium transition ${mode === "markdown" ? "bg-ink text-paper" : "text-muted hover:text-ink"}`}
                disabled={saving} onClick={() => setMode("markdown")}
              >Markdown</button>
            </div>
          )}
          {expanded && mode === "structured" && (
            <button
              className="rounded-full border border-line px-2.5 py-1 text-xs transition hover:bg-stonepanel"
              onClick={draftFromConversations}
              disabled={saving || generating}
              title="Fill empty brief fields from your brainstorm and chat conversations"
            >{generating ? "Drafting…" : "Draft from chats"}</button>
          )}
          {expanded && (
            <button
              aria-expanded={showVersions}
              className={`rounded-full border px-2.5 py-1 text-xs transition ${showVersions ? "border-ink bg-ink text-paper" : "border-line hover:bg-stonepanel"}`}
              onClick={toggleVersions}
              disabled={versionsLoading}
            >{versionsLoading ? "Loading…" : "History"}</button>
          )}
          {autoFilled && (
            <span className="text-xs font-medium text-emerald-600">auto-filled from chat</span>
          )}
          <button
            className={`rounded-full border px-2.5 py-1 text-xs transition ${dirty ? "border-amber-500 bg-amber-50 text-amber-700 hover:bg-amber-100" : "border-line hover:bg-stonepanel"}`}
            onClick={save}
            disabled={saving || !dirty}
          >{saving ? "Saving…" : saved ? "Saved" : "Save"}</button>
        </div>
      </div>

      {error && <p role="alert" className="px-4 pb-2 text-xs text-red-700">{error}</p>}
      {expanded && (
        <div id="brief-editor-panel" className={`${standalone ? "mx-auto w-full max-w-4xl" : "max-h-[280px] overflow-y-auto"} px-4 pb-6`}>
          {generateNotice && <p role="status" className="mb-2 text-xs text-emerald-700">{generateNotice}</p>}
          {showVersions && (
            <div className="mb-3 max-h-40 space-y-1 overflow-y-auto rounded-md border border-line bg-white/60 p-2">
              {versionsLoading && <p role="status" className="p-1 text-xs text-muted">Loading versions…</p>}
              {versionsError && <p role="alert" className="p-1 text-xs text-red-700">{versionsError} <button className="underline" onClick={() => void loadVersions()}>Retry</button></p>}
              {!versionsLoading && !versionsError && versions.length === 0 && (
                <p className="p-1 text-xs text-muted">No earlier versions. Saved revisions will appear here.</p>
              )}
              {versions.map(v => (
                <div key={v.id} className="flex items-center gap-2 rounded bg-stonepanel/50 px-2 py-1">
                  <span className="text-xs font-medium">v{v.version}</span>
                  <span className="flex-1 truncate text-xs text-muted">{new Date(v.created_at).toLocaleString()}</span>
                  <span className="rounded-full bg-white px-1.5 py-0.5 text-xs text-muted">{v.source === "auto_extract" ? "Auto" : "Manual"}</span>
                  <button className="text-xs text-accent underline" onClick={() => void restoreVersion(v.version)} disabled={saving || generating}>Restore</button>
                </div>
              ))}
            </div>
          )}
          {totalFields > 0 && mode === "structured" && (
            <div className="mb-2 flex items-center gap-2 text-xs text-muted">
              <div className="h-1 flex-1 overflow-hidden rounded-full bg-line">
                <div className="h-full rounded-full bg-ink transition-colors" style={{ width: `${(filledCount / totalFields) * 100}%` }} />
              </div>
            </div>
          )}

          {mode === "structured" ? (
            <div className="space-y-2">
              {sections.map((sec) => (
                <div key={sec.section}>
                  <div className="label mb-1 text-xs">{sec.section}</div>
                  <div className="grid gap-1.5 sm:grid-cols-2">
                    {sec.fields.map((field) => (
                      <div key={field.key} className={field.type === "textarea" ? "sm:col-span-2" : ""}>
                        <label className="label mb-1 block" htmlFor={`brief-field-${field.key}`}>{field.label}</label>
                        {field.type === "textarea" ? (
                          <textarea
                            id={`brief-field-${field.key}`}
                            className="input min-h-[72px] px-2 py-1 text-xs"
                            value={fieldValues[field.key] || ""}
                            onChange={e => updateField(field.key, e.target.value)}
                            placeholder={field.placeholder}
                          />
                        ) : (
                          <input
                            id={`brief-field-${field.key}`}
                            className="input px-2 py-1 text-xs"
                            value={fieldValues[field.key] || ""}
                            onChange={e => updateField(field.key, e.target.value)}
                            placeholder={field.placeholder}
                          />
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <textarea
              className={`input px-2 py-1 font-mono text-xs leading-4 ${standalone ? "min-h-[320px]" : "min-h-[160px]"}`}
              value={markdown}
              onChange={e => setMarkdown(e.target.value)}
              placeholder="# Project brief..."
            />
          )}
        </div>
      )}
    </div>
  );
}
