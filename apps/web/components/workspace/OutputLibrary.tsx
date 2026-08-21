"use client";
import { api, OutputDocument, OutputVersion, ApprovalRecordOut, askAIOnText } from "@/lib/api";
import { useState, useEffect } from "react";
import { Sparkles } from "lucide-react";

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

export function OutputLibrary({ projectId, outputs, reload }: { projectId: number; outputs: OutputDocument[]; reload: () => void }) {
  const [critique, setCritique] = useState("");
  const [critiqueScores, setCritiqueScores] = useState<Record<string, string>>({});
  const [activeTab, setActiveTab] = useState("all");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editContent, setEditContent] = useState("");
  const [versions, setVersions] = useState<OutputVersion[]>([]);
  const [showVersions, setShowVersions] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [exportTemplate, setExportTemplate] = useState("strategy_deck");
  const [visualStyle, setVisualStyle] = useState("editorial_minimal");
  const [showExports, setShowExports] = useState(false);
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
      reload();
    });
    es.addEventListener("output_rejected", (e) => {
      const data = JSON.parse(e.data);
      setCollabNotice(`${data.user} rejected output`);
      reload();
    });
    es.onerror = () => { setCollabNotice(""); };
    return () => { es.close(); };
  }, [projectId, reload]);

  async function runCritique(id: number) {
    const res = await api<{ content_markdown: string; scores_json: string | object }>(`/outputs/${id}/critique`, { method: "POST", body: JSON.stringify({ mode: critiqueMode }) });
    setCritique(res.content_markdown);
    const scores = typeof res.scores_json === "string" ? JSON.parse(res.scores_json) : res.scores_json;
    setCritiqueScores(scores || {});
    setCritiqueId(id);
  }
  async function submitForReview(id: number) {
    await api(`/outputs/${id}/submit`, { method: "POST", body: JSON.stringify({}) });
    await reload();
  }
  async function approveOutput(id: number) {
    await api(`/outputs/${id}/approve`, { method: "POST", body: JSON.stringify({}) });
    await reload();
  }
  async function rejectOutput(id: number) {
    await api(`/outputs/${id}/reject`, { method: "POST", body: JSON.stringify({}) });
    await reload();
  }
  async function loadApprovals(id: number) {
    const a = await api<ApprovalRecordOut[]>(`/outputs/${id}/approvals`);
    setApprovals(a);
    setShowApprovals(id);
  }
  async function updateStatus(id: number, status: string) {
    await api(`/outputs/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) });
    await reload();
  }
  async function startEdit(output: OutputDocument) {
    setEditingId(output.id);
    setEditTitle(output.title);
    setEditContent(output.content_markdown);
  }
  async function saveEdit(id: number) {
    await api(`/outputs/${id}`, { method: "PUT", body: JSON.stringify({ title: editTitle, content_markdown: editContent, content_json: {} }) });
    setEditingId(null);
    await reload();
  }
  async function loadVersions(id: number) {
    const v = await api<OutputVersion[]>(`/outputs/${id}/versions`);
    setVersions(v);
    setShowVersions(id);
  }
  async function exportFile(kind: "markdown" | "indesign" | "deck-json" | "docx" | "idml" | "pptx") {
    const qs = `?template=${exportTemplate}&visual_style=${visualStyle}`;
    if (kind === "docx" || kind === "idml" || kind === "pptx") {
      const res = await fetch(`${API_BASE}/projects/${projectId}/exports/${kind}${qs}`, { method: "POST", credentials: "include" });
      if (!res.ok) { setError("Export failed"); return; }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const filenames: Record<string, string> = { docx: "brandstack_export.docx", idml: "brandstack_deck.idml", pptx: "brandstack_deck.pptx" };
      a.href = url; a.download = filenames[kind]; a.click();
      URL.revokeObjectURL(url);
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
  }

  const filtered = activeTab === "all"
    ? outputs
    : outputs.filter(o => categoryTabs.find(t => t.key === activeTab)?.types.includes(o.output_type));

  return (
    <aside className="flex min-h-0 flex-col border-l border-line bg-stonepanel/35 p-3">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold">Outputs</h3>
        <button className="text-[11px] text-muted hover:text-ink" onClick={() => setShowExports(!showExports)}>Export</button>
      </div>

      {collabNotice && (
        <div className="mb-2 rounded-md bg-accent/10 px-2 py-1 text-[10px] text-accent transition-opacity">
          {collabNotice}
        </div>
      )}

      {showExports && (
        <div className="mb-3 rounded-lg border border-line bg-white/60 p-2">
          <div className="flex gap-1.5">
            <select className="input flex-1 text-[10px]" value={exportTemplate} onChange={e => setExportTemplate(e.target.value)}>
              <option value="strategy_deck">Strategy Deck</option>
              <option value="naming_presentation">Naming</option>
              <option value="brand_guidelines">Guidelines</option>
              <option value="experience_blueprint">Experience</option>
            </select>
            <select className="input flex-1 text-[10px]" value={visualStyle} onChange={e => setVisualStyle(e.target.value)}>
              <option value="editorial_minimal">Editorial</option>
              <option value="luxury_classic">Luxury</option>
              <option value="cultural_contemporary">Cultural</option>
            </select>
          </div>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            <button className="rounded-full border border-line px-2 py-0.5 text-[10px] hover:bg-white" onClick={() => exportFile("markdown")}>MD</button>
            <button className="rounded-full border border-line px-2 py-0.5 text-[10px] hover:bg-white" onClick={() => exportFile("docx")}>DOCX</button>
            <button className="rounded-full border border-line px-2 py-0.5 text-[10px] hover:bg-white" onClick={() => exportFile("deck-json")}>JSON</button>
            <button className="rounded-full border border-line px-2 py-0.5 text-[10px] hover:bg-white" onClick={() => exportFile("indesign")}>IDJS</button>
            <button className="rounded-full border border-line px-2 py-0.5 text-[10px] hover:bg-white" onClick={() => exportFile("idml")}>IDML</button>
            <button className="rounded-full border border-line px-2 py-0.5 text-[10px] hover:bg-white" onClick={() => exportFile("pptx")}>PPTX</button>
          </div>
        </div>
      )}

      <div className="mb-2 flex flex-wrap gap-1">
        {categoryTabs.map(tab => (
          <button
            key={tab.key}
            className={`rounded-full px-2 py-0.5 text-[10px] transition ${activeTab === tab.key ? "bg-ink text-paper" : "bg-white/60 text-muted hover:bg-white"}`}
            onClick={() => setActiveTab(tab.key)}
          >{tab.label}</button>
        ))}
      </div>

      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto">
        {filtered.map(output => (
          <div key={output.id} className="rounded-lg border border-line bg-white/70 p-2.5">
            {editingId === output.id ? (
              <div className="space-y-1.5">
                <input className="input text-xs" value={editTitle} onChange={e => setEditTitle(e.target.value)} />
                <textarea className="input min-h-[160px] text-xs" value={editContent} onChange={e => setEditContent(e.target.value)} />
                <div className="flex flex-wrap gap-1.5">
                  <button className="studio-button text-[11px] px-2.5 py-1" onClick={() => saveEdit(output.id)}>Save</button>
                  <button className="studio-button-secondary text-[11px] px-2.5 py-1" onClick={() => setEditingId(null)}>Cancel</button>
                  <div className="ml-auto flex items-center gap-1">
                    <select className="input px-1.5 py-0.5 text-[10px] text-muted" value={askAIInstruction} onChange={e => setAskAIInstruction(e.target.value)}>
                      <option value="improve">Improve</option>
                      <option value="expand">Expand</option>
                      <option value="shorten">Shorten</option>
                      <option value="critique">Critique</option>
                      <option value="translate">Translate CN</option>
                    </select>
                    <button
                      className="flex items-center gap-1 rounded-full border border-accent/30 px-2 py-0.5 text-[10px] text-accent hover:bg-accent/10 transition"
                      onClick={async () => {
                        const selected = window.getSelection()?.toString() || editContent;
                        if (!selected.trim()) return;
                        setAskAILoading(true);
                        try {
                          const result = await askAIOnText(selected, askAIInstruction);
                          setEditContent(prev => prev.replace(selected, result));
                        } catch (err: any) {
                          setError(err.message || "AI request failed");
                        } finally {
                          setAskAILoading(false);
                        }
                      }}
                      disabled={askAILoading}
                    >
                      <Sparkles className="h-3 w-3" />
                      {askAILoading ? "..." : "Ask AI"}
                    </button>
                  </div>
                </div>
              </div>
            ) : (
              <>
                <div className="flex items-center gap-1.5">
                  <span className="min-w-0 flex-1 truncate text-[10px] uppercase tracking-wider text-muted">{output.output_type.replace(/_/g, " ")}</span>
                  <select
                    className={`rounded-full px-1.5 py-0.5 text-[9px] uppercase tracking-wider border-0 cursor-pointer ${statusClasses[output.status] || statusClasses.draft}`}
                    value={output.status}
                    onChange={e => updateStatus(output.id, e.target.value)}
                  >
                    {statusOptions.map(s => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
                  </select>
                </div>
                <div className="mt-1 text-xs font-medium">{output.title}</div>
                <p className="mt-0.5 line-clamp-3 text-[11px] leading-4 text-muted">{output.content_markdown}</p>
                <div className="mt-1.5 flex flex-wrap gap-2 text-[10px]">
                  <select className="rounded border border-line bg-transparent px-1 text-[9px] text-muted" value={critiqueMode} onChange={e => setCritiqueMode(e.target.value)}>
                    <option value="red_team">Red Team</option>
                    <option value="internal">Internal</option>
                  </select>
                  <button className="text-accent hover:underline" onClick={() => runCritique(output.id)}>Critique</button>
                  <button className="text-muted hover:text-ink" onClick={() => startEdit(output)}>Edit</button>
                  <button className="text-muted hover:text-ink" onClick={() => loadVersions(output.id)}>History</button>
                  <button className="text-muted hover:text-ink" onClick={() => loadApprovals(output.id)}>Approvals</button>
                  {output.status === "draft" && <button className="text-blue-600 hover:underline" onClick={() => submitForReview(output.id)}>Submit</button>}
                  {output.status === "reviewed" && <button className="text-green-600 hover:underline" onClick={() => approveOutput(output.id)}>Approve</button>}
                  {output.status === "reviewed" && <button className="text-red-600 hover:underline" onClick={() => rejectOutput(output.id)}>Reject</button>}
                </div>
                {showVersions === output.id && versions.length > 0 && (
                  <div className="mt-2 space-y-1 border-t border-line pt-1.5">
                    {versions.map(v => (
                      <div key={v.id} className="rounded bg-stonepanel/50 p-1.5">
                        <div className="text-[9px] uppercase tracking-wider text-muted">v{v.version} · {new Date(v.created_at).toLocaleDateString()}</div>
                        <p className="mt-0.5 line-clamp-2 text-[10px] text-muted">{v.content_markdown}</p>
                      </div>
                    ))}
                  </div>
                )}
                {showApprovals === output.id && approvals.length > 0 && (
                  <div className="mt-2 space-y-1 border-t border-line pt-1.5">
                    {approvals.map(a => (
                      <div key={a.id} className="rounded bg-stonepanel/50 p-1.5">
                        <div className="text-[9px] uppercase tracking-wider text-muted">{a.action} · {a.user_name} · {new Date(a.created_at).toLocaleDateString()}</div>
                        {a.comment && <p className="mt-0.5 text-[10px] text-muted">{a.comment}</p>}
                      </div>
                    ))}
                  </div>
                )}
                {critiqueId === output.id && critique && (
                  <div className="mt-2 rounded-lg bg-ink p-2.5 text-paper">
                    {Object.keys(critiqueScores).length > 0 && (
                      <div className="mb-2 flex flex-wrap gap-1">
                        {Object.entries(critiqueScores).map(([key, val]) => (
                          <span key={key} className={`rounded-full px-1.5 py-0.5 text-[9px] uppercase tracking-wider ${val === "Strong" ? "bg-emerald-500/20 text-emerald-300" : val === "Medium" ? "bg-amber-500/20 text-amber-300" : "bg-red-500/20 text-red-300"}`}>
                            {key.replace(/_/g, " ")}: {val}
                          </span>
                        ))}
                      </div>
                    )}
                    <pre className="max-h-[200px] overflow-auto whitespace-pre-wrap font-sans text-[10px] leading-4">{critique}</pre>
                    <button className="mt-1 text-[10px] text-paper/60 hover:text-paper" onClick={() => { setCritique(""); setCritiqueId(null); }}>Close</button>
                  </div>
                )}
              </>
            )}
          </div>
        ))}
        {filtered.length === 0 && <p className="text-xs text-muted">No outputs yet. Save chat responses as outputs to build your project memory.</p>}
      </div>
    </aside>
  );
}
