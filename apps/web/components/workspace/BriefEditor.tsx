"use client";
import { api } from "@/lib/api";
import { useEffect, useState, useRef } from "react";

type BriefField = { key: string; label: string; type: "text" | "textarea"; placeholder: string };
type BriefSection = { section: string; fields: BriefField[] };

export function BriefEditor({ projectId, onSaved }: { projectId: number; onSaved?: () => void }) {
  const [mode, setMode] = useState<"structured" | "markdown">("structured");
  const [sections, setSections] = useState<BriefSection[]>([]);
  const [fieldValues, setFieldValues] = useState<Record<string, string>>({});
  const [markdown, setMarkdown] = useState("");
  const [saved, setSaved] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [autoFilled, setAutoFilled] = useState(false);
  const savedFieldsRef = useRef<Record<string, string>>({});
  const savedMarkdownRef = useRef("");

  useEffect(() => {
    Promise.all([
      api<{ content_markdown: string; content_json: string }>(`/projects/${projectId}/brief`),
      api<{ fields: BriefSection[]; project_type: string }>(`/projects/${projectId}/brief-fields`),
    ]).then(([briefRes, fieldsRes]) => {
      setSections(fieldsRes.fields);
      let parsedJson: any = {};
      try { parsedJson = typeof briefRes.content_json === "string" ? JSON.parse(briefRes.content_json) : (briefRes.content_json || {}); } catch {}
      if (parsedJson.fields) {
        setFieldValues(parsedJson.fields);
        savedFieldsRef.current = { ...parsedJson.fields };
        setMarkdown(briefRes.content_markdown || "");
        savedMarkdownRef.current = briefRes.content_markdown || "";
        setMode("structured");
      } else if (briefRes.content_markdown && briefRes.content_markdown.trim()) {
        setMarkdown(briefRes.content_markdown);
        savedMarkdownRef.current = briefRes.content_markdown;
        setMode("markdown");
      } else {
        setMode("structured");
      }
      setDirty(false);
      setLoaded(true);
    }).catch(console.error);
  }, [projectId]);

  function updateField(key: string, value: string) {
    setFieldValues(prev => {
      const next = { ...prev, [key]: value };
      const changed = JSON.stringify(next) !== JSON.stringify(savedFieldsRef.current);
      setDirty(changed);
      return next;
    });
  }

  async function save() {
    if (mode === "structured") {
      await api(`/projects/${projectId}/brief`, {
        method: "PUT",
        body: JSON.stringify({ content_markdown: "", content_json: { fields: fieldValues } }),
      });
    } else {
      await api(`/projects/${projectId}/brief`, {
        method: "PUT",
        body: JSON.stringify({ content_markdown: markdown, content_json: {} }),
      });
    }
    onSaved?.();
    savedFieldsRef.current = { ...fieldValues };
    savedMarkdownRef.current = markdown;
    setDirty(false);
    setSaved(true); setTimeout(() => setSaved(false), 1600);
  }

  async function refreshFromServer() {
    try {
      const briefRes = await api<{ content_markdown: string; content_json: string }>(`/projects/${projectId}/brief`);
      let parsedJson: any = {};
      try { parsedJson = typeof briefRes.content_json === "string" ? JSON.parse(briefRes.content_json) : (briefRes.content_json || {}); } catch {}
      if (parsedJson.fields) {
        const newFields = parsedJson.fields;
        // Only update if there are new/changed values the user hasn't manually edited
        setFieldValues(prev => {
          const merged = { ...prev };
          let changed = false;
          for (const [key, val] of Object.entries(newFields)) {
            if (val && !prev[key]) {
              merged[key] = val as string;
              changed = true;
            }
          }
          if (changed) {
            savedFieldsRef.current = { ...merged };
            setAutoFilled(true);
            setTimeout(() => setAutoFilled(false), 2000);
          }
          return changed ? merged : prev;
        });
      }
    } catch (e) {
      // ignore refresh errors
    }
  }

  // Listen for brief_updated events from chat stream (auto-extraction at intake step)
  useEffect(() => {
    function handleBriefUpdated() {
      refreshFromServer();
    }
    window.addEventListener("brief_updated", handleBriefUpdated);
    return () => window.removeEventListener("brief_updated", handleBriefUpdated);
  }, [projectId]);

  const filledCount = Object.values(fieldValues).filter(v => v && v.trim()).length;
  const totalFields = sections.reduce((acc, s) => acc + s.fields.length, 0);

  if (!loaded) return (
    <div className="shrink-0 border-b border-line bg-white/35 px-4 py-2">
      <div className="label">Project Brief</div>
    </div>
  );

  return (
    <div className="shrink-0 border-b border-line bg-white/35">
      <div className="flex items-center justify-between px-4 py-2">
        <button
          className="flex items-center gap-2 text-sm font-medium hover:opacity-70 transition"
          onClick={() => setExpanded(!expanded)}
        >
          <span className={`text-xs transition-transform ${expanded ? "rotate-90" : ""}`}>▶</span>
          Project Brief
          {totalFields > 0 && (
            <span className="text-xs text-muted">
              {filledCount}/{totalFields} filled
            </span>
          )}
          {dirty && (
            <span className="text-[10px] font-medium text-amber-600">unsaved</span>
          )}
        </button>
        <div className="flex items-center gap-1.5">
          {expanded && (
            <div className="flex rounded-md border border-line bg-white/60 p-0.5">
              <button
                className={`rounded px-2 py-0.5 text-[11px] font-medium transition ${mode === "structured" ? "bg-ink text-paper" : "text-muted hover:text-ink"}`}
                onClick={() => setMode("structured")}
              >Form</button>
              <button
                className={`rounded px-2 py-0.5 text-[11px] font-medium transition ${mode === "markdown" ? "bg-ink text-paper" : "text-muted hover:text-ink"}`}
                onClick={() => setMode("markdown")}
              >MD</button>
            </div>
          )}
          {autoFilled && (
            <span className="text-[10px] font-medium text-emerald-600">auto-filled from chat</span>
          )}
          <button
            className={`rounded-full border px-2.5 py-1 text-[11px] transition ${dirty ? "border-amber-500 bg-amber-50 text-amber-700 hover:bg-amber-100" : "border-line hover:bg-stonepanel"}`}
            onClick={save}
            disabled={!dirty && !saved}
          >{saved ? "Saved" : dirty ? "Save *" : "Save"}</button>
        </div>
      </div>

      {expanded && (
        <div className="max-h-[280px] overflow-y-auto px-4 pb-3">
          {totalFields > 0 && mode === "structured" && (
            <div className="mb-2 flex items-center gap-2 text-[11px] text-muted">
              <div className="h-1 flex-1 overflow-hidden rounded-full bg-line">
                <div className="h-full rounded-full bg-ink transition-all" style={{ width: `${(filledCount / totalFields) * 100}%` }} />
              </div>
            </div>
          )}

          {mode === "structured" ? (
            <div className="space-y-2">
              {sections.map((sec) => (
                <div key={sec.section}>
                  <div className="label mb-1 text-[10px]">{sec.section}</div>
                  <div className="grid gap-1.5 sm:grid-cols-2">
                    {sec.fields.map((field) => (
                      <div key={field.key} className={field.type === "textarea" ? "sm:col-span-2" : ""}>
                        {field.type === "textarea" ? (
                          <textarea
                            className="input min-h-[40px] px-2 py-1 text-xs"
                            value={fieldValues[field.key] || ""}
                            onChange={e => updateField(field.key, e.target.value)}
                            placeholder={field.label}
                          />
                        ) : (
                          <input
                            className="input px-2 py-1 text-xs"
                            value={fieldValues[field.key] || ""}
                            onChange={e => updateField(field.key, e.target.value)}
                            placeholder={field.label}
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
              className="input min-h-[80px] px-2 py-1 font-mono text-xs leading-4"
              value={markdown}
              onChange={e => { setMarkdown(e.target.value); setDirty(e.target.value !== savedMarkdownRef.current); }}
              placeholder="# Project Brief..."
            />
          )}
        </div>
      )}
    </div>
  );
}
