"use client";
import { humanize } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { MarkdownText } from "./MarkdownText";
import { api, OutputDocument, OutputVersion, ApprovalRecordOut, askAIOnText, responseError } from "@/lib/api";
import { useState, useEffect, useRef } from "react";
import { FileText, Sparkles } from "lucide-react";
import { Card, CardHeader } from "@/components/ui/card";
import { ClientFeedbackPanel } from "./ClientFeedbackPanel";
import { DecisionLogPanel } from "./DecisionLogPanel";
import { ExportHistoryList } from "./ExportHistoryList";
import { OutputComments } from "./OutputComments";

const statusClasses: Record<string, string> = {
  approved: "bg-ink text-paper",
  reviewed: "bg-accent/15 text-ink",
  draft: "bg-stonepanel text-muted",
  rejected: "bg-red-100 text-red-700",
  used_in_deck: "bg-white text-muted"
};

const statusOptions = ["draft", "reviewed", "approved", "rejected", "used_in_deck"];

const categoryTabs = [
  { key: "all", label: "All", types: [] as string[] },
  { key: "brainstorm", label: "Brainstorm", types: ["brainstorm_context"] },
  { key: "strategy", label: "Strategy", types: ["context_analysis", "audience", "brand_opportunity", "positioning", "brand_story", "pillars"] },
  { key: "naming", label: "Naming", types: ["naming"] },
  { key: "experience", label: "Experience", types: ["experience_blueprint", "design_sensory_cues", "visual_identity_brief"] },
  { key: "deck", label: "Deck", types: ["deck_outline"] },
  { key: "client", label: "Client", types: ["client_review", "client_email", "final_handover", "critique"] },
];

export function OutputLibrary({ projectId, outputs, reload }: { projectId: number; outputs: OutputDocument[]; reload: () => void | Promise<void> }) {
  const [showFeedback, setShowFeedback] = useState(false);
  const [showDecisions, setShowDecisions] = useState(false);
  const [exportRevision, setExportRevision] = useState(0);
  const [feedbackRevision, setFeedbackRevision] = useState(0);
  const [feedbackCount, setFeedbackCount] = useState<number | null>(null);
  const [critique, setCritique] = useState("");
  const [critiqueScores, setCritiqueScores] = useState<Record<string, string>>({});
  const [activeTab, setActiveTab] = useState("all");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editContent, setEditContent] = useState("");
  const [versions, setVersions] = useState<OutputVersion[]>([]);
  const [showVersions, setShowVersions] = useState<number | null>(null);
  const [showComments, setShowComments] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [editNotice, setEditNotice] = useState("");
  const [pending, setPending] = useState<Record<string, boolean>>({});
  const pendingRef = useRef(new Set<string>());
  const editTextarea = useRef<HTMLTextAreaElement>(null);
  const editorGeneration = useRef(0);
  const drafts = useRef<Record<number, { title: string; content: string }>>({});
  const editor = useRef<{ id: number | null; title: string; content: string }>({ id: null, title: "", content: "" });
  function updateEdit(change: Partial<{title: string; content: string}>) {
    const next = { ...editor.current, ...change };
    editor.current = next;
    if (next.id !== null) drafts.current[next.id] = { title: next.title, content: next.content };
    setEditTitle(next.title); setEditContent(next.content);
    setEditNotice("");
  }
  async function runAction(key: string, action: () => Promise<void>) {
    if (pendingRef.current.has(key)) return;
    pendingRef.current.add(key);
    setPending(previous => ({ ...previous, [key]: true }));
    setError("");
    try { await action(); }
    catch (err) { setError(err instanceof Error ? err.message : "Could not complete this action. Try again."); }
    finally {
      pendingRef.current.delete(key);
      setPending(previous => { const next = { ...previous }; delete next[key]; return next; });
    }
  }

  const [exportTemplate, setExportTemplate] = useState("strategy_deck");
  const [visualStyle, setVisualStyle] = useState("editorial_minimal");
  const [showExports, setShowExports] = useState(false);
  const exportTrigger = useRef<HTMLButtonElement>(null);
  const readingTrigger = useRef<HTMLButtonElement | null>(null);
  const [readingId, setReadingId] = useState<number | null>(null);
  const readingOutput = outputs.find(output => output.id === readingId);
  const [critiqueId, setCritiqueId] = useState<number | null>(null);
  const [critiqueMode, setCritiqueMode] = useState("red_team");
  const [approvals, setApprovals] = useState<ApprovalRecordOut[]>([]);
  const [showApprovals, setShowApprovals] = useState<number | null>(null);
  const [askAILoading, setAskAILoading] = useState(false);
  const [askAIInstruction, setAskAIInstruction] = useState("improve");
  const [collabNotice, setCollabNotice] = useState("");

  const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "/api";

  useEffect(() => {
    const es = new EventSource(`${API_BASE}/projects/${projectId}/outputs/events`, { withCredentials: true });
    es.addEventListener("output_created", (e) => {
      const data = JSON.parse(e.data);
      setCollabNotice(`${data.user} created "${data.title}"`);
      reload();
    });
    es.addEventListener("output_updated", (e) => {
      const data = JSON.parse(e.data);
      setCollabNotice(`${data.user} updated "${data.title}" (v${data.version})`);
      reload();
    });
    es.addEventListener("output_status_changed", (e) => {
      const data = JSON.parse(e.data);
      setCollabNotice(`${data.user} changed status to ${data.status}`);
      reload();
    });
    es.addEventListener("output_submitted", (e) => {
      const data = JSON.parse(e.data);
      setCollabNotice(`${data.user} submitted for review`);
      reload();
    });
    es.addEventListener("output_approved", (e) => {
      const data = JSON.parse(e.data);
      setCollabNotice(`${data.user} approved output`);
      setFeedbackRevision(value => value + 1);
      reload();
    });
    es.addEventListener("output_rejected", (e) => {
      const data = JSON.parse(e.data);
      setCollabNotice(`${data.user} requested changes`);
      setFeedbackRevision(value => value + 1);
      reload();
    });
    es.addEventListener("client_feedback", () => {
      setCollabNotice("New client feedback. Open Client feedback to follow up.");
      setFeedbackRevision(value => value + 1);
    });
    es.addEventListener("feedback_updated", () => setFeedbackRevision(value => value + 1));
    // Recover comments that arrived while the connection was interrupted.
    es.addEventListener("connected", () => setFeedbackRevision(value => value + 1));
    es.onerror = () => { setCollabNotice(""); };
    return () => { es.close(); };
  }, [projectId, reload]);

  async function runCritique(id: number) {
    await runAction(`critique:${id}`, async () => {
      const res = await api<{ content_markdown: string; scores_json: string | object }>(`/outputs/${id}/critique`, { method: "POST", body: JSON.stringify({ mode: critiqueMode }) });
      setCritique(res.content_markdown);
      const scores = typeof res.scores_json === "string" ? JSON.parse(res.scores_json) : res.scores_json;
      setCritiqueScores(scores || {});
      setCritiqueId(id);
    });
  }
  async function submitForReview(id: number) {
    await runAction(`submit:${id}`, async () => {
      await api(`/outputs/${id}/submit`, { method: "POST", body: JSON.stringify({}) });
      await reload();
    });
  }
  async function approveOutput(id: number) {
    await runAction(`approve:${id}`, async () => {
      await api(`/outputs/${id}/approve`, { method: "POST", body: JSON.stringify({}) });
      await reload();
    });
  }
  async function rejectOutput(id: number) {
    await runAction(`reject:${id}`, async () => {
      await api(`/outputs/${id}/reject`, { method: "POST", body: JSON.stringify({}) });
      await reload();
    });
  }
  async function loadApprovals(id: number) {
    await runAction(`approvals:${id}`, async () => {
      const result = await api<ApprovalRecordOut[]>(`/outputs/${id}/approvals`);
      setApprovals(result); setShowApprovals(id);
    });
  }
  async function updateStatus(id: number, status: string) {
    await runAction(`status:${id}`, async () => {
      await api(`/outputs/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) });
      await reload();
    });
  }
  function startEdit(output: OutputDocument) {
    editorGeneration.current++;
    const draft = drafts.current[output.id] || { title: output.title, content: output.content_markdown };
    drafts.current[output.id] = draft;
    editor.current = { id: output.id, ...draft };
    setEditingId(output.id); setEditTitle(draft.title); setEditContent(draft.content); setEditNotice(""); setError("");
  }
  function cancelEdit() {
    editorGeneration.current++;
    if (editor.current.id !== null) delete drafts.current[editor.current.id];
    editor.current = { id: null, title: "", content: "" };
    setEditingId(null); setEditNotice("");
  }
  async function saveEdit(id: number) {
    const submitted = { ...(drafts.current[id] || { title: editTitle, content: editContent }) };
    await runAction(`save:${id}`, async () => {
      await api(`/outputs/${id}`, { method: "PUT", body: JSON.stringify({ title: submitted.title, content_markdown: submitted.content, content_json: {} }) });
      const currentDraft = drafts.current[id];
      if (currentDraft?.title === submitted.title && currentDraft.content === submitted.content) {
        delete drafts.current[id];
        if (editor.current.id === id) { editor.current.id = null; setEditingId(null); }
      } else if (editor.current.id === id) {
        setEditNotice("Earlier edits saved. Your newer changes still need saving.");
      }
      await reload();
    });
  }
  async function loadVersions(id: number) {
    await runAction(`versions:${id}`, async () => {
      const result = await api<OutputVersion[]>(`/outputs/${id}/versions`);
      setVersions(result); setShowVersions(id);
    });
  }
  async function exportFile(kind: "markdown" | "indesign" | "deck-json" | "docx" | "idml" | "pptx" | "pdf") {
    const qs = `?template=${exportTemplate}&visual_style=${visualStyle}`;
    if (kind === "docx" || kind === "idml" || kind === "pptx" || kind === "pdf") {
      const res = await fetch(`${API_BASE}/projects/${projectId}/exports/${kind}${qs}`, { method: "POST", credentials: "include" });
      if (!res.ok) {
        if (kind === "pdf") throw await responseError(res);
        setError("Export failed"); return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const filenames: Record<string, string> = { docx: "brandstack_export.docx", idml: "brandstack_deck.idml", pptx: "brandstack_deck.pptx", pdf: "brandstack_export.pdf" };
      a.href = url; a.download = filenames[kind]; a.click();
      URL.revokeObjectURL(url);
      setExportRevision(v => v + 1);
      return;
    }
    const content = await api<string | object>(`/projects/${projectId}/exports/${kind}${qs}`, { method: "POST" });
    const text = typeof content === "string" ? content : JSON.stringify(content, null, 2);
    const mimeTypes: Record<string, string> = { "markdown": "text/markdown", "indesign": "text/javascript", "deck-json": "application/json" };
    const filenames: Record<string, string> = { "markdown": "brandstack_export.md", "indesign": "brandstack_deck.idjs", "deck-json": "brandstack_deck.json" };
    const blob = new Blob([text], { type: mimeTypes[kind] });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = filenames[kind]; a.click();
    setExportRevision(v => v + 1);
  }

  const filtered = activeTab === "all"
    ? outputs
    : outputs.filter(o => categoryTabs.find(t => t.key === activeTab)?.types.includes(o.output_type));

  return (
    <aside className="flex min-h-0 flex-1 flex-col bg-white p-4 sm:px-8 sm:py-6">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold">{showFeedback ? "Client feedback" : "Outputs"}</h3>
        <button ref={exportTrigger} className="min-h-10 text-sm text-muted hover:text-ink" onClick={() => { setShowFeedback(false); setShowDecisions(false); setShowExports(!showExports); }}>Export</button>
      </div>

      <div className="mb-4 grid grid-cols-3 gap-1 rounded-md bg-paper p-1" aria-label="Project library views">
        <button className={`min-h-11 rounded-md px-2 text-xs font-medium ${!showFeedback && !showDecisions ? "bg-white text-ink shadow-sm" : "text-muted"}`} aria-pressed={!showFeedback && !showDecisions} onClick={() => { setShowFeedback(false); setShowDecisions(false); }}>Saved outputs</button>
        <button className={`min-h-11 rounded-md px-2 text-xs font-medium ${showFeedback ? "bg-white text-ink shadow-sm" : "text-muted"}`} aria-pressed={showFeedback} onClick={() => { setShowFeedback(true); setShowDecisions(false); }}>Client feedback{feedbackCount !== null && feedbackCount > 0 && <span className="ml-2 inline-flex min-w-5 items-center justify-center rounded-full bg-ink px-1.5 py-0.5 text-paper">{feedbackCount}</span>}</button>
        <button className={`min-h-11 rounded-md px-2 text-xs font-medium ${showDecisions ? "bg-white text-ink shadow-sm" : "text-muted"}`} aria-pressed={showDecisions} onClick={() => { setShowFeedback(false); setShowDecisions(true); }}>Decisions</button>
      </div>
      <div className={showDecisions ? "flex min-h-0 flex-1 flex-col" : "hidden"}>
        <DecisionLogPanel key={projectId} projectId={projectId} outputs={outputs} />
      </div>
      <div className={showFeedback ? "flex min-h-0 flex-1 flex-col" : "hidden"}>
        <ClientFeedbackPanel key={projectId} projectId={projectId} revision={feedbackRevision} outputs={outputs} onCountChange={setFeedbackCount} onOpenOutput={output => { setShowFeedback(false); setActiveTab("all"); startEdit(output); }} />
      </div>
      {!showFeedback && !showDecisions && <>
      {error && !showExports && <p role="alert" className="mb-2 rounded-md bg-red-50 p-2 text-xs text-red-700">{error}</p>}
      {editNotice && <p role="status" className="mb-2 text-xs text-amber-700">{editNotice}</p>}
      {collabNotice && (
        <div role="status" className="mb-2 rounded-md bg-accent/10 px-2 py-1 text-xs text-accent transition-opacity">
          {collabNotice}
        </div>
      )}

      {showExports && (
        <Dialog open={showExports} onOpenChange={setShowExports}><DialogContent onCloseAutoFocus={event => { event.preventDefault(); exportTrigger.current?.focus(); }} className="max-h-[85dvh] overflow-y-auto sm:max-w-xl"><DialogHeader><DialogTitle>Export project</DialogTitle><DialogDescription>Exports include project outputs, including private drafts. Review the file before sharing it.</DialogDescription></DialogHeader>{error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}<div>
          <p className="label mb-3">Deck settings</p>
          <div className="flex gap-1.5">
            <select aria-label="Deck template" className="input flex-1 text-xs" value={exportTemplate} onChange={e => setExportTemplate(e.target.value)}>
              <option value="strategy_deck">Strategy deck</option>
              <option value="naming_presentation">Naming</option>
              <option value="brand_guidelines">Guidelines</option>
              <option value="experience_blueprint">Experience</option>
            </select>
            <select aria-label="Deck visual style" className="input flex-1 text-xs" value={visualStyle} onChange={e => setVisualStyle(e.target.value)}>
              <option value="editorial_minimal">Editorial</option>
              <option value="luxury_classic">Luxury</option>
              <option value="cultural_contemporary">Cultural</option>
            </select>
          </div>
          <p className="my-3 text-xs leading-5 text-muted">Deck settings apply to JSON, PowerPoint, and InDesign. PDF, Word, and Markdown include the full written strategy.</p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            <button className="min-h-11 rounded-md border border-line px-3 py-2 text-xs hover:bg-stonepanel" disabled={pending["export:markdown"]} onClick={() => void runAction("export:markdown", () => exportFile("markdown"))}>Markdown</button>
            <button className="min-h-11 rounded-md border border-line px-3 py-2 text-xs hover:bg-stonepanel" disabled={pending["export:docx"]} onClick={() => void runAction("export:docx", () => exportFile("docx"))}>Word</button>
            <button className="min-h-11 rounded-md border border-line px-3 py-2 text-xs hover:bg-stonepanel" disabled={pending["export:pdf"]} aria-busy={!!pending["export:pdf"]} onClick={() => void runAction("export:pdf", () => exportFile("pdf"))}>{pending["export:pdf"] ? "Preparing PDF…" : "PDF"}</button>
            <button className="min-h-11 rounded-md border border-line px-3 py-2 text-xs hover:bg-stonepanel" disabled={pending["export:deck-json"]} onClick={() => void runAction("export:deck-json", () => exportFile("deck-json"))}>Deck JSON</button>
            <button className="min-h-11 rounded-md border border-line px-3 py-2 text-xs hover:bg-stonepanel" disabled={pending["export:indesign"]} onClick={() => void runAction("export:indesign", () => exportFile("indesign"))}>InDesign script</button>
            <button className="min-h-11 rounded-md border border-line px-3 py-2 text-xs hover:bg-stonepanel" disabled={pending["export:idml"]} onClick={() => void runAction("export:idml", () => exportFile("idml"))}>IDML</button>
            <button className="min-h-11 rounded-md border border-line px-3 py-2 text-xs hover:bg-stonepanel" disabled={pending["export:pptx"]} onClick={() => void runAction("export:pptx", () => exportFile("pptx"))}>PowerPoint</button>
          </div>
          <ExportHistoryList projectId={projectId} revision={exportRevision} />
        </div></DialogContent></Dialog>
      )}

      <p className="mb-3 text-xs leading-5 text-muted">Drafts are private. Submit work when it is ready for client review.</p>
      <div className="mb-2 flex flex-wrap gap-1">
        {categoryTabs.map(tab => (
          <button
            key={tab.key}
            className={`rounded-full px-2 py-0.5 text-xs transition ${activeTab === tab.key ? "bg-ink text-paper" : "bg-white/60 text-muted hover:bg-white"}`}
            onClick={() => setActiveTab(tab.key)}
          >{tab.label}</button>
        ))}
      </div>

      <div className="workspace-scroll min-h-0 flex-1 space-y-4 overflow-y-auto">
        {filtered.map(output => (
          <Card key={output.id} data-output-id={output.id} interactive className="p-4 sm:p-5">
            {editingId === output.id ? (
              <div className="space-y-1.5">
                <input className="input text-xs" value={editTitle} aria-label="Output title" onChange={e => updateEdit({title:e.target.value})} />
                {["reviewed", "approved", "used_in_deck"].includes(output.status) && <p className="rounded-md bg-paper p-3 text-xs leading-5 text-muted">Saving changes creates a private draft and removes this direction from client review. Submit it again when the revision is ready.</p>}
                <textarea ref={editTextarea} className="input min-h-[360px] text-base leading-7" value={editContent} aria-label="Output content" onChange={e => updateEdit({content:e.target.value})} />
                <div className="flex flex-wrap gap-1.5">
                  <button disabled={pending[`save:${output.id}`] || askAILoading} className="studio-button text-xs px-2.5 py-1" onClick={() => void saveEdit(output.id)}>{pending[`save:${output.id}`] ? "Saving…" : "Save"}</button>
                  <button className="studio-button-secondary text-xs px-2.5 py-1" onClick={cancelEdit}>Cancel</button>
                  <div className="ml-auto flex items-center gap-1">
                    <select className="input px-1.5 py-0.5 text-xs text-muted" aria-label="AI edit instruction" value={askAIInstruction} onChange={e => setAskAIInstruction(e.target.value)}>
                      <option value="improve">Improve</option>
                      <option value="expand">Expand</option>
                      <option value="shorten">Shorten</option>
                      <option value="critique">Critique</option>
                      <option value="translate">Translate to Chinese</option>
                    </select>
                    <button
                      className="flex items-center gap-1 rounded-full border border-accent/30 px-2 py-0.5 text-xs text-accent hover:bg-accent/10 transition"
                      onClick={async () => {
                        const originalContent = editor.current.content;
                        const textarea = editTextarea.current;
                        const hasSelection = textarea && textarea.selectionEnd > textarea.selectionStart;
                        const start = hasSelection ? textarea.selectionStart : 0;
                        const end = hasSelection ? textarea.selectionEnd : originalContent.length;
                        const selected = originalContent.slice(start, end);
                        if (!selected.trim()) return;
                        const generation = editorGeneration.current;
                        setAskAILoading(true);
                        setError("");
                        try {
                          const result = await askAIOnText(selected, askAIInstruction);
                          if (editor.current.id === output.id && editor.current.content === originalContent && editorGeneration.current === generation) {
                            updateEdit({content: originalContent.slice(0, start) + result + originalContent.slice(end)});
                          } else {
                            setError("The output changed while AI was working. Your edits were kept; try again when ready.");
                          }
                        } catch (err: any) {
                          setError(err.message || "AI request failed");
                        } finally {
                          setAskAILoading(false);
                        }
                      }}
                      disabled={askAILoading || pending[`save:${output.id}`]}
                    >
                      <Sparkles className="h-3 w-3" />
                      {askAILoading ? "Working…" : "Ask AI"}
                    </button>
                  </div>
                </div>
              </div>
            ) : (
              <>
                <CardHeader
                  icon={<FileText size={16} />}
                  title={<button className="min-h-8 text-left text-base font-semibold hover:text-accent" onClick={event => { readingTrigger.current = event.currentTarget; setReadingId(output.id); }}>{output.title}</button>}
                  meta={<><span className="uppercase tracking-wider">{humanize(output.output_type)}</span><span aria-hidden="true">·</span><span>{["reviewed", "approved", "used_in_deck"].includes(output.status) ? "Visible in client review" : "Studio only"}{output.agent_id === "system_summary" ? " · Workflow summary" : ""}</span></>}
                  actions={<select
                    className={`rounded-full px-2.5 py-1 text-xs font-medium border-0 cursor-pointer ${statusClasses[output.status] || statusClasses.draft}`}
                    aria-label={`Status for ${output.title}`}
                    disabled={pending[`status:${output.id}`]}
                    value={output.status}
                    onChange={e => updateStatus(output.id, e.target.value)}
                  >
                    {statusOptions.map(s => <option key={s} value={s}>{humanize(s)}</option>)}
                  </select>}
                />
                <p className="mt-3 line-clamp-3 text-sm leading-6 text-muted">{output.content_markdown.replace(/^#{1,6}\s+/gm, "").replace(/[*_`]/g, "").replace(/^\s*[-*_]{3,}\s*$/gm, " ").replace(/^[-*]\s+/gm, "").replace(/\|/g, " ").replace(/\s+/g, " ").trim()} </p>
                <div className="mt-3 flex flex-wrap items-center gap-x-1 gap-y-1 border-t border-line pt-2 text-xs [&>button]:flex [&>button]:min-h-8 [&>button]:items-center [&>button]:rounded-md [&>button]:px-2 [&>button:hover]:bg-stonepanel">
                  <select className="min-h-8 rounded border border-line bg-transparent px-1 text-xs text-muted" aria-label="Critique mode" value={critiqueMode} onChange={e => setCritiqueMode(e.target.value)}>
                    <option value="red_team">Red team</option>
                    <option value="internal">Internal</option>
                  </select>
                  <button className="text-accent hover:underline" disabled={pending[`critique:${output.id}`]} onClick={() => void runCritique(output.id)}>Critique</button>
                  <button className="text-muted hover:text-ink" onClick={() => startEdit(output)}>Edit</button>
                  <button className="text-muted hover:text-ink" aria-expanded={showVersions === output.id} disabled={pending[`versions:${output.id}`]} onClick={() => { if (showVersions === output.id) { setShowVersions(null); } else { void loadVersions(output.id); } }}>History</button>
                  <button className="text-muted hover:text-ink" aria-expanded={showApprovals === output.id} disabled={pending[`approvals:${output.id}`]} onClick={() => { if (showApprovals === output.id) { setShowApprovals(null); } else { void loadApprovals(output.id); } }}>Approvals</button>
                  <button className="text-muted hover:text-ink" aria-expanded={showComments === output.id} onClick={() => setShowComments(showComments === output.id ? null : output.id)}>Comments</button>
                  {output.status === "draft" && <button className="text-blue-600 hover:underline" disabled={pending[`submit:${output.id}`]} onClick={() => void submitForReview(output.id)}>Submit</button>}
                  {output.status === "reviewed" && <button className="text-green-600 hover:underline" disabled={pending[`approve:${output.id}`]} onClick={() => void approveOutput(output.id)}>Approve</button>}
                  {output.status === "reviewed" && <button className="text-red-600 hover:underline" disabled={pending[`reject:${output.id}`]} onClick={() => void rejectOutput(output.id)}>Reject</button>}
                </div>
                {showVersions === output.id && (
                  <div className="mt-2 space-y-1 border-t border-line pt-1.5">
                    {versions.length === 0 && <p className="p-2 text-xs text-muted">No earlier versions. Saved revisions will appear here.</p>}
                    {versions.map(v => (
                      <div key={v.id} className="rounded bg-stonepanel/50 p-1.5">
                        <div className="text-xs uppercase tracking-wider text-muted">v{v.version} · {new Date(v.created_at).toLocaleDateString()}</div>
                        <p className="mt-0.5 line-clamp-2 text-xs text-muted">{v.content_markdown}</p>
                      </div>
                    ))}
                  </div>
                )}
                {showComments === output.id && <OutputComments projectId={projectId} outputId={output.id} />}
                {showApprovals === output.id && (
                  <div className="mt-2 space-y-1 border-t border-line pt-1.5">
                    {approvals.length === 0 && <p className="p-2 text-xs text-muted">No reviews yet. Submit this output when it is ready for review.</p>}
                    {approvals.map(a => (
                      <div key={a.id} className="rounded bg-stonepanel/50 p-1.5">
                        <div className="text-xs uppercase tracking-wider text-muted">{a.action === "rejected" ? "Changes requested" : a.action} · {a.signer_name || a.user_name || "Studio"}{a.client_access_id != null ? " (client)" : ""} · {new Date(a.created_at).toLocaleDateString()}</div>
                        {a.comment && <p className="mt-0.5 text-xs text-muted">{a.comment}</p>}
                      </div>
                    ))}
                  </div>
                )}
                {critiqueId === output.id && critique && (
                  <div className="mt-2 rounded-lg bg-ink p-2.5 text-paper">
                    {Object.keys(critiqueScores).length > 0 && (
                      <div className="mb-2 flex flex-wrap gap-1">
                        {Object.entries(critiqueScores).map(([key, val]) => (
                          <span key={key} className={`rounded-full px-1.5 py-0.5 text-xs uppercase tracking-wider ${val === "Strong" ? "bg-emerald-500/20 text-emerald-300" : val === "Medium" ? "bg-amber-500/20 text-amber-300" : "bg-red-500/20 text-red-300"}`}>
                            {humanize(key)}: {val}
                          </span>
                        ))}
                      </div>
                    )}
                    <pre className="max-h-[200px] overflow-auto whitespace-pre-wrap font-sans text-xs leading-4">{critique}</pre>
                    <button className="mt-1 text-xs text-paper/60 hover:text-paper" onClick={() => { setCritique(""); setCritiqueId(null); }}>Close</button>
                  </div>
                )}
              </>
            )}
          </Card>
        ))}
        {filtered.length === 0 && <div className="rounded-lg border border-dashed border-line p-5"><h3 className="text-sm font-medium">{outputs.length ? "No outputs in this category" : "No saved outputs yet"}</h3><p className="mt-2 text-sm leading-6 text-muted">{outputs.length ? "Choose All to see every saved output." : "Save a chat or brainstorm reply as an output. Each output keeps its versions, reviews, and exports here."}</p>{outputs.length > 0 && <button className="mt-3 text-sm text-accent underline" onClick={() => setActiveTab("all")}>Show all outputs</button>}</div>}
      </div>
      </>}
      <Dialog open={!!readingOutput} onOpenChange={open => { if (!open) setReadingId(null); }}><DialogContent onCloseAutoFocus={event => { event.preventDefault(); readingTrigger.current?.focus(); }} className="flex max-h-[90dvh] flex-col overflow-hidden sm:max-w-4xl"><DialogHeader className="shrink-0 pr-8"><DialogTitle className="text-[28px] sm:text-[32px]">{readingOutput?.title}</DialogTitle><DialogDescription>{readingOutput?.output_type.replace(/_/g," ")} · Version {readingOutput?.version} · {readingOutput && ["reviewed","approved","used_in_deck"].includes(readingOutput.status) ? "Visible in client review" : "Studio only"}</DialogDescription></DialogHeader><div className="workspace-scroll min-h-0 overflow-y-auto py-3"><MarkdownText content={readingOutput?.content_markdown || ""} className="client-prose mx-auto max-w-[72ch] text-base"/></div><div className="shrink-0 border-t border-line pt-4"><Button variant="outline" onClick={() => { if (readingOutput) startEdit(readingOutput); setReadingId(null); }}>Edit output</Button></div></DialogContent></Dialog>
    </aside>
  );
}
