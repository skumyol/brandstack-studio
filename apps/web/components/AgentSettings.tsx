"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { AgentRole, ModelInfo, api, listAgentSettings, resetAgentSetting, saveAgentSetting } from "@/lib/api";
import { ModelPicker } from "@/components/workspace/ModelPicker";

const ROLE_HELP: Record<string, string> = {
  conversation_agent: "Your lead strategist for conversation, drafts, and recommendations. Auto chooses a model for the task.",
  memory_curator: "Keeps project facts, preferences, and corrections in sync with your conversations.",
  source_analyst: "Reads uploaded documents and visual references. Choose a model with image support for scans and images.",
  research_analyst: "Investigates questions on the web and returns findings linked to sources.",
  strategy_critic: "Checks drafts for weak evidence, contradictions, and strategic gaps.",
  embedding: "Powers project search. A model change takes effect when project content is next indexed.",
};
const MODE_HELP: Record<string, string> = {
  memory_curator: "Record only logs proposed notes without changing project knowledge. Apply saves explicit user statements; inferences stay proposals.",
  source_analyst: "Record only reads and indexes sources without proposing project knowledge. Apply also proposes facts for review.",
  research_analyst: "Record only saves research findings. Apply also proposes implications for project knowledge.",
  strategy_critic: "Record only saves critiques without revising drafts. Apply can reconcile findings into draft revisions.",
};
const PROMPT_EXAMPLES: Record<string, string> = {
  conversation_agent: "Lead with a recommendation. Explain the trade-off and cite the project fact that supports it.",
  memory_curator: "Keep dates and budgets precise. Preserve uncertainty in the user's wording.",
  source_analyst: "Describe typography and materials separately. Keep original-language names in the transcription.",
  research_analyst: "Prioritize evidence from the target market. Flag findings based only on search snippets.",
  strategy_critic: "Focus on audience relevance and commercial feasibility. Suggest one practical repair per issue.",
};
const EMBED_PROVIDERS = [["openrouter", "OpenRouter"], ["qwen", "Qwen"], ["mock", "Offline preview"]];
const instructions = (role: AgentRole) => typeof role.options?.prompt_instructions === "string" ? role.options.prompt_instructions : "";
const modeLabel = (role: AgentRole) => !role.enabled || role.mode === "off" ? "Off" : role.mode === "shadow" ? "Record only" : "Active";

function RoleRow({ role, models, expanded, onToggle, onSaved }: {
  role: AgentRole; models: ModelInfo[]; expanded: boolean; onToggle: () => void; onSaved: (saved: AgentRole) => void;
}) {
  const [draft, setDraft] = useState(role);
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const pending = useRef(false);
  useEffect(() => setDraft(role), [role]);
  const dirty = draft.provider !== role.provider || draft.model !== role.model || draft.enabled !== role.enabled || draft.mode !== role.mode || instructions(draft) !== instructions(role);
  const customized = role.provider !== role.default_provider || role.model !== role.default_model || !role.enabled || role.mode !== role.default_mode || !!instructions(role);
  const lead = role.role === "conversation_agent";
  const embedding = role.kind === "embedding";
  const id = `agent-${role.role}`;
  const modelName = draft.provider === "auto" ? "Auto" : models.find(m => m.provider === draft.provider && m.model === draft.model)?.label || draft.model;
  function edit(values: Partial<AgentRole>) { setDraft(previous => ({ ...previous, ...values })); setMessage(""); }
  async function save(reset = false) {
    if (pending.current) return;
    pending.current = true; setBusy(reset ? "reset" : "save"); setError(""); setMessage("");
    try {
      let saved: AgentRole;
      if (reset) {
        await resetAgentSetting(role.role);
        saved = { ...role, provider: role.default_provider, model: role.default_model, enabled: true, mode: role.default_mode, options: {} };
      } else {
        saved = await saveAgentSetting(role.role, { provider: draft.provider, model: draft.model, enabled: draft.enabled, mode: draft.mode, options: { ...draft.options, prompt_instructions: instructions(draft).trim() } });
      }
      onSaved(saved); setMessage(reset ? "Defaults restored." : "Saved. Applies to future requests.");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not save. Your draft is still here."); }
    finally { pending.current = false; setBusy(""); }
  }
  return <article aria-label={role.label} className="min-w-0 border-b border-line last:border-b-0">
    <h3>
      <button type="button" id={`${id}-trigger`} aria-expanded={expanded} aria-controls={`${id}-editor`} onClick={onToggle} className="flex min-h-16 w-full items-center gap-3 px-4 py-3 text-left hover:bg-stonepanel/60 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-accent">
        <span className="min-w-0 flex-1"><span className="block text-sm font-medium">{role.label}</span><span className="mt-1 block truncate text-xs text-muted">{modelName}{instructions(role) ? " · Custom prompt" : ""}</span></span>
        <span className="shrink-0 text-xs text-muted">{dirty ? "Unsaved" : modeLabel(role)}</span>
        <ChevronDown size={16} aria-hidden="true" className={`shrink-0 transition-transform motion-reduce:transition-none ${expanded ? "rotate-180" : ""}`} />
      </button>
    </h3>
    <div id={`${id}-editor`} role="region" aria-labelledby={`${id}-trigger`} hidden={!expanded} className="border-t border-line p-4 sm:p-5">
      <p className="mb-4 text-sm leading-6 text-muted">{ROLE_HELP[role.role]}</p>
      <form onSubmit={event => { event.preventDefault(); void save(); }} aria-busy={!!busy}>
        <fieldset disabled={!!busy} className="min-w-0 space-y-4">
          <div className="grid min-w-0 gap-4 sm:grid-cols-2">
            {embedding ? <>
              <div><label className="label" htmlFor={`${id}-provider`}>Provider</label><select id={`${id}-provider`} className="input mt-1" value={draft.provider} onChange={e => edit({ provider: e.target.value })}>{EMBED_PROVIDERS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></div>
              <div><label className="label" htmlFor={`${id}-model`}>Embedding model</label><input id={`${id}-model`} required className="input mt-1" value={draft.model} onChange={e => edit({ model: e.target.value })} /></div>
            </> : <>
              <div className="min-w-0"><p id={`${id}-model-label`} className="label mb-1">Model</p><div role="group" aria-labelledby={`${id}-model-label`}><ModelPicker title={`Choose model for ${role.label}`} disabled={!!busy} provider={draft.provider} model={draft.model} models={models} onChange={(provider, model) => edit({ provider, model })} /></div></div>
              {!lead && <div><label className="label" htmlFor={`${id}-mode`}>Run mode</label><select id={`${id}-mode`} className="input mt-1" value={!draft.enabled ? "off" : draft.mode} onChange={e => edit({ enabled: e.target.value !== "off", mode: e.target.value as AgentRole["mode"] })}><option value="off">Off</option><option value="shadow">Record only</option><option value="apply">Apply</option></select></div>}
            </>}
          </div>
          {embedding ? <label className="flex min-h-11 items-center gap-2 text-sm"><input type="checkbox" checked={draft.enabled} onChange={e => edit({ enabled: e.target.checked })} />Enable project search embeddings</label> : !lead && <p className="text-xs leading-5 text-muted">{MODE_HELP[role.role]}</p>}
          {!embedding && <div className="space-y-3 border-t border-line pt-4">
            <div><label className="label" htmlFor={`${id}-prompt`}>Additional instructions</label><p id={`${id}-prompt-help`} className="mt-1 text-xs leading-5 text-muted">Add tone, priorities, examples, or review criteria. These apply to this role across your projects, alongside the defaults and task format. Workflow step overrides are managed in <a href="#prompt-overrides-title" className="underline underline-offset-2">Prompts</a>.</p></div>
            <textarea id={`${id}-prompt`} aria-describedby={`${id}-prompt-help ${id}-count`} className="input min-h-36 resize-y font-mono text-sm leading-6" rows={6} maxLength={6000} value={instructions(draft)} onChange={e => edit({ options: { ...draft.options, prompt_instructions: e.target.value } })} placeholder={PROMPT_EXAMPLES[role.role]} />
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted"><span id={`${id}-count`}>{instructions(draft).length.toLocaleString()} / 6,000 characters</span><button type="button" className="min-h-11 underline underline-offset-2" disabled={!instructions(draft)} onClick={() => edit({ options: { ...draft.options, prompt_instructions: "" } })}>Clear instructions</button></div>
            <details className="rounded border border-line">
              <summary className="cursor-pointer px-3 py-3 text-sm">Default role instructions</summary>
              <p className="px-3 pb-3 text-xs leading-5 text-muted">Task-specific instructions, project context, and required output formats are added when this role runs.</p>
              <pre className="max-h-64 overflow-y-auto whitespace-pre-wrap break-words border-t border-line bg-stonepanel/50 p-3 font-mono text-xs leading-6">{role.default_prompt}</pre>
            </details>
          </div>}
          <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
            <button type="submit" className="studio-button text-sm" disabled={!dirty}>{busy === "save" ? "Saving…" : "Save changes"}</button>
            <button type="button" className="studio-button-secondary text-sm" disabled={!dirty} onClick={() => { setDraft(role); setError(""); setMessage(""); }}>Discard</button>
            <button type="button" className="min-h-11 px-2 text-xs text-muted underline underline-offset-2 sm:ml-auto" disabled={!customized && !dirty} onClick={() => void save(true)}>{busy === "reset" ? "Restoring…" : "Restore defaults"}</button>
          </div>
        </fieldset>
        {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
        {message && <p role="status" className="mt-3 text-sm text-emerald-700">{message}</p>}
      </form>
    </div>
  </article>;
}

export function AgentSettings() {
  const [roles, setRoles] = useState<AgentRole[]>([]);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [modelsError, setModelsError] = useState(false);
  const loadModels = useCallback(async () => {
    try { const result = await api<ModelInfo[]>("/models"); setModels(Array.isArray(result) ? result : []); setModelsError(false); }
    catch { setModelsError(true); }
  }, []);
  const load = useCallback(async () => {
    setLoading(true); setError("");
    try { const result = await listAgentSettings(); setRoles(Array.isArray(result?.roles) ? result.roles : []); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not load AI team settings."); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); void loadModels(); }, [load, loadModels]);
  return <section aria-labelledby="agent-settings-title" className="mt-10 space-y-4">
    <div className="flex flex-wrap items-baseline justify-between gap-2"><h2 id="agent-settings-title" className="display-title text-2xl">AI team</h2><span className="text-xs text-muted">Personal settings · all your projects</span></div>
    <p className="text-sm leading-6 text-muted">Choose a role to adjust its model and instructions. Manage connections in <a href="#provider-keys-title" className="underline underline-offset-2">Provider keys</a>. Without a usable connection, requests use offline preview.</p>
    {loading && <p role="status" className="text-sm text-muted">Loading AI team…</p>}
    {error && <p role="alert" className="text-sm text-red-700">{error} <button className="min-h-11 underline" onClick={() => void load()}>Retry AI team</button></p>}
    {modelsError && <p role="alert" className="text-sm text-red-700">Model recommendations could not load. <button className="min-h-11 underline" onClick={() => void loadModels()}>Retry models</button></p>}
    {!loading && !error && (roles.length ? <div className="overflow-hidden rounded border border-line">{roles.map(role => <RoleRow key={role.role} role={role} models={models} expanded={expanded === role.role} onToggle={() => setExpanded(previous => previous === role.role ? null : role.role)} onSaved={saved => setRoles(previous => previous.map(row => row.role === saved.role ? saved : row))} />)}</div> : <p className="text-sm text-muted">No AI roles are available. <button className="min-h-11 underline" onClick={() => void load()}>Reload AI team</button></p>)}
  </section>;
}
