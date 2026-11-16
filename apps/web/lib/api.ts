const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "/api";

export function getToken() {
  return null;
}
export function setToken(_token: string) {}
export function clearToken() {}

export class ApiError extends Error {
  constructor(message: string, public status: number, public retryAfter?: number) {
    super(message);
    this.name = "ApiError";
  }
}

export async function responseError(res: Response): Promise<ApiError> {
  let message = `Request failed (${res.status}). Try again.`;
  let retryAfter = Number(res.headers.get("Retry-After")) || undefined;
  try {
    const body = await res.json();
    if (typeof body.detail === "string" && body.detail.trim()) message = body.detail;
    else if (Array.isArray(body.detail)) {
      const details = body.detail.flatMap((item: { loc?: (string | number)[]; msg?: string }) => {
        if (typeof item?.msg !== "string") return [];
        const field = Array.isArray(item.loc) ? item.loc.filter(part => part !== "body").join(".") : "";
        return [field ? `${field}: ${item.msg}` : item.msg];
      });
      if (details.length) message = details.join("; ");
    }
    if (!retryAfter && typeof body.retry_after === "number") retryAfter = body.retry_after;
  } catch {
    // Proxies can return HTML or empty bodies. Keep a readable status message.
  }
  if (res.status === 429) {
    if (message === "Rate limit exceeded") message = "Too many requests at once.";
    if (retryAfter && retryAfter > 0) {
      const seconds = Math.ceil(retryAfter);
      message += ` Try again in ${seconds} ${seconds === 1 ? "second" : "seconds"}.`;
    }
  }
  return new ApiError(message, res.status, retryAfter);
}

const MAX_AUTO_RETRY_SECONDS = 5;

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  let res = await fetch(`${API_BASE}${path}`, { ...options, headers, credentials: "include" });
  // Reads are idempotent: when rate-limited briefly, wait and retry once
  // instead of surfacing an error for a page load or step switch.
  const method = (options.method || "GET").toUpperCase();
  if (res.status === 429 && method === "GET") {
    const wait = Number(res.headers.get("Retry-After")) || 0;
    if (wait > 0 && wait <= MAX_AUTO_RETRY_SECONDS) {
      await new Promise(resolve => setTimeout(resolve, wait * 1000));
      res = await fetch(`${API_BASE}${path}`, { ...options, headers, credentials: "include" });
    }
  }
  if (!res.ok) throw await responseError(res);
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return res.json();
  return res.text() as T;
}

export type Project = { can_edit?: boolean; id: number; name: string; project_type: string; market: string; client_name: string; operator_name: string; stage: string; status: string; org_id?: number | null; style_profile_id?: number | null };
export type WorkflowStatus = "blocked" | "not_started" | "active" | "in_progress" | "completed" | "skipped";
export type WorkflowStep = { id: number; step_key: string; label: string; status: WorkflowStatus; order_index: number; assignee_id?: number | null; assignee_name?: string; due_date?: string };
export type ProjectMember = { id: number; name: string; email: string };
export type WorkItem = { project_id: number; project_name: string; step_key: string; label: string; status: WorkflowStatus; assignee_id: number | null; assignee_name: string; mine: boolean; due_date: string; overdue: boolean; due_soon: boolean };
export type WorkFeed = { today: string; steps: WorkItem[]; feedback: { project_id: number; project_name: string; open: number; latest_at: string | null }[] };
export type OutputComment = { id: number; output_document_id: number; user_id: number; author: string; body: string; created_at: string };

/** "2026-11-14" → "Fri 14 Nov"; relative label for near dates. */
export function formatDue(due: string, today = new Date().toISOString().slice(0, 10)): string {
  if (!due) return "";
  const d = new Date(`${due}T00:00:00`);
  const t = new Date(`${today}T00:00:00`);
  const days = Math.round((d.getTime() - t.getTime()) / 86400000);
  if (days === 0) return "Due today";
  if (days === 1) return "Due tomorrow";
  if (days < 0) return `${-days} day${days === -1 ? "" : "s"} overdue`;
  return `Due ${d.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" })}`;
}
export type OutputDocument = { id: number; project_id: number; title: string; output_type: string; content_markdown: string; status: string; version: number; agent_id: string; model_id: string };
export type OutputVersion = { id: number; output_document_id: number; version: number; content_markdown: string; created_at: string };
export type ModelInfo = { provider: string; model: string; label: string; good_for: string[]; supports_image_gen?: boolean };

export type OpenRouterModel = {
  id: string;
  name: string;
  vendor: string;
  description: string;
  context_length: number;
  max_completion_tokens: number;
  input_modalities: string[];
  output_modalities: string[];
  supports_tools: boolean;
  supports_reasoning: boolean;
  is_free: boolean;
  prompt_price_per_m: number;
  completion_price_per_m: number;
};

export async function listOpenRouterModels(q: string = ""): Promise<OpenRouterModel[]> {
  const qs = q ? `?q=${encodeURIComponent(q)}` : "";
  return api<OpenRouterModel[]>(`/models/openrouter${qs}`);
}
export type ChatMessageOut = { id: number; role: string; content: string; provider: string; model: string; agent: string; workflow_step: string; thread_id: number };
export type ChatThread = { id: number; project_id: number; workflow_step: string; title: string; is_archived: boolean; message_count: number; created_at: string; updated_at: string };

export type Organization = { id: number; name: string; slug: string; created_at: string };
export type OrgMember = { id: number; org_id: number; user_id: number; role: string; email: string; name: string; created_at: string };
export type ClientAccessOut = { id: number; project_id: number; email: string; token: string; role: string; created_at: string; expires_at: string | null };
export type ApprovalRecordOut = { id: number; output_document_id: number; user_id: number; action: string; comment: string; user_name: string; created_at: string; signer_name?: string; client_access_id?: number | null };
export type FeedbackItemOut = { id: number; project_id: number; output_document_id: number | null; stakeholder: string; feedback_text: string; severity: string; status: string; action: string; created_at: string };
export type StyleProfile = { id: number; org_id: number; name: string; font: string; accent: string; grid: string; margin: number };
export type ProjectTemplate = { id: number; org_id: number | null; name: string; project_type: string; workflow_steps_json: string | any[]; brief_template_json: string | any };

export type ProjectSummary = {
  id: number; name: string; project_type: string; stage: string; market: string; client_name: string;
  progress_pct: number; completed_steps: number; total_steps: number; active_step: string | null;
  output_count: number; message_count: number; last_activity: string | null; org_id: number | null;
};

export type DashboardStats = {
  total_projects: number; total_outputs: number; total_messages: number; total_critiques: number;
  projects_by_type: Record<string, number>;
  projects: ProjectSummary[];
};

export type ProjectAnalytics = {
  project_id: number; project_name: string; project_type: string; stage: string;
  progress: { total_steps: number; completed_steps: number; percentage: number; active_step: { step_key: string; label: string } | null };
  outputs: { total: number; by_type: Record<string, number>; by_status: Record<string, number> };
  activity: { chat_messages: number; critiques: number; decisions: number; feedback: number; sources: number };
  brief: { has_brief: boolean; version: number };
  last_activity: string | null; created_at: string | null;
};

export type HermesStatus = { enabled: boolean; mode: string; streaming_mode: string };

export async function getHermesStatus(): Promise<HermesStatus> {
  return api<HermesStatus>("/hermes/status");
}

export type SourceMaterialOut = {
  id: number;
  project_id: number;
  title: string;
  source_type: string;
  content: string;
  url: string;
  file_path: string;
  mime_type: string;
  file_size: number;
};

export async function uploadSourceMaterial(projectId: number, file: File, title?: string): Promise<SourceMaterialOut> {
  const formData = new FormData();
  formData.append("file", file);
  if (title) formData.append("title", title);
  const res = await fetch(`${API_BASE}/projects/${projectId}/source-materials/upload`, {
    method: "POST",
    body: formData,
    credentials: "include",
  });
  if (!res.ok) throw await responseError(res);
  return res.json();
}

export async function deleteSourceMaterial(id: number): Promise<void> {
  await api(`/source-materials/${id}`, { method: "DELETE" });
}

export type IntentClassifyOut = {
  agent: string;
  workflow_step: string;
  method: string;
};

export async function classifyIntent(message: string, currentStep: string = ""): Promise<IntentClassifyOut> {
  return api<IntentClassifyOut>("/intent/classify", {
    method: "POST",
    body: JSON.stringify({ message, current_step: currentStep }),
  });
}

export async function askAIOnText(selectedText: string, instruction: string = "improve"): Promise<string> {
  const res = await api<{ response: string }>("/outputs/ask-ai", {
    method: "POST",
    body: JSON.stringify({ selected_text: selectedText, instruction }),
  });
  return res.response;
}

export type PromptTemplateOut = {
  id: number;
  user_id: number;
  name: string;
  key: string;
  version: number;
  content: string;
  is_active: boolean;
  created_at: string;
};

export async function listPromptTemplates(key?: string): Promise<PromptTemplateOut[]> {
  const qs = key ? `?key=${encodeURIComponent(key)}` : "";
  return api<PromptTemplateOut[]>(`/prompt-templates${qs}`);
}

export async function createPromptTemplate(name: string, key: string, content: string): Promise<PromptTemplateOut> {
  return api<PromptTemplateOut>("/prompt-templates", {
    method: "POST",
    body: JSON.stringify({ name, key, content }),
  });
}

export async function deletePromptTemplate(id: number): Promise<void> {
  await api(`/prompt-templates/${id}`, { method: "DELETE" });
}

export type BriefVersionOut = {
  id: number;
  brief_id: number;
  version: number;
  content_markdown: string;
  content_json: string | Record<string, any>;
  source: string;
  created_at: string;
};

export async function listBriefVersions(projectId: number): Promise<BriefVersionOut[]> {
  return api<BriefVersionOut[]>(`/projects/${projectId}/brief/versions`);
}

export async function restoreBriefVersion(projectId: number, version: number): Promise<BriefOut> {
  return api<BriefOut>(`/projects/${projectId}/brief/versions/${version}/restore`, { method: "POST" });
}

export async function generateBriefDraft(projectId: number, provider: string = "auto", model: string = "auto"): Promise<{ fields: Record<string, string>; generated: Record<string, string>; raw: string }> {
  return api(`/projects/${projectId}/brief/generate`, { method: "POST", body: JSON.stringify({ provider, model }) });
}

export type BriefOut = { id: number; project_id: number; content_markdown: string; content_json: string; version: number; updated_at: string };

export type DecisionOut = { id: number; project_id: number; decision: string; rationale: string; linked_output_ids: string | number[]; created_at: string };

export async function listDecisions(projectId: number): Promise<DecisionOut[]> {
  return api<DecisionOut[]>(`/projects/${projectId}/decisions`);
}

export async function createDecision(projectId: number, payload: { decision: string; rationale: string; linked_output_ids: number[] }): Promise<DecisionOut> {
  return api<DecisionOut>(`/projects/${projectId}/decisions`, { method: "POST", body: JSON.stringify(payload) });
}

export type ExportJobOut = { id: number; project_id: number; export_type: string; status: string; file_reference: string; created_at: string };

export async function listExportJobs(projectId: number): Promise<ExportJobOut[]> {
  return api<ExportJobOut[]>(`/projects/${projectId}/export-jobs`);
}

export type StyleProfilePayload = { name: string; font: string; accent: string; grid: string; margin: number };
export type ProjectTemplatePayload = { name: string; project_type: string; workflow_steps: Record<string, unknown>[]; brief_template: Record<string, unknown> };

export async function listStyleProfiles(orgId: number): Promise<StyleProfile[]> {
  return api<StyleProfile[]>(`/organizations/${orgId}/styles`);
}

export async function createStyleProfile(orgId: number, payload: StyleProfilePayload): Promise<StyleProfile> {
  return api<StyleProfile>(`/organizations/${orgId}/styles`, { method: "POST", body: JSON.stringify(payload) });
}

export async function updateStyleProfile(styleId: number, payload: StyleProfilePayload): Promise<StyleProfile> {
  return api<StyleProfile>(`/styles/${styleId}`, { method: "PATCH", body: JSON.stringify(payload) });
}

export async function deleteStyleProfile(styleId: number): Promise<void> {
  await api(`/styles/${styleId}`, { method: "DELETE" });
}

export async function listOrgTemplates(orgId: number): Promise<ProjectTemplate[]> {
  return api<ProjectTemplate[]>(`/organizations/${orgId}/templates`);
}

export async function listGlobalTemplates(): Promise<ProjectTemplate[]> {
  return api<ProjectTemplate[]>("/templates");
}

export async function createProjectTemplate(orgId: number, payload: ProjectTemplatePayload): Promise<ProjectTemplate> {
  return api<ProjectTemplate>(`/organizations/${orgId}/templates`, { method: "POST", body: JSON.stringify(payload) });
}

export async function deleteProjectTemplate(templateId: number): Promise<void> {
  await api(`/templates/${templateId}`, { method: "DELETE" });
}

export async function createProjectFromTemplate(payload: Record<string, unknown>): Promise<Project> {
  return api<Project>("/projects/from-template", { method: "POST", body: JSON.stringify(payload) });
}

export async function updatePromptTemplate(id: number, payload: { name?: string; content?: string; is_active?: boolean }): Promise<PromptTemplateOut> {
  return api<PromptTemplateOut>(`/prompt-templates/${id}`, { method: "PATCH", body: JSON.stringify(payload) });
}

export type UsageStats = {
  total_requests: number; total_input_tokens: number; total_output_tokens: number; total_cost_estimate: number;
  by_provider: Record<string, { requests?: number; input_tokens?: number; output_tokens?: number; cost_estimate?: number }>;
  by_model: Record<string, { requests?: number; input_tokens?: number; output_tokens?: number; cost_estimate?: number }>;
  by_day: Record<string, { requests?: number; input_tokens?: number; output_tokens?: number; cost_estimate?: number }>;
};

export type UsageRecord = {
  id: number; user_id: number; project_id: number | null; provider: string; model: string; agent: string;
  workflow_step: string; input_tokens: number; output_tokens: number; cost_estimate: number; created_at: string;
};

export async function getUsageStats(days: number): Promise<UsageStats> {
  return api<UsageStats>(`/usage?days=${days}`);
}

export async function listUsageRecords(limit: number = 25): Promise<UsageRecord[]> {
  return api<UsageRecord[]>(`/usage/records?limit=${limit}`);
}

// ── Project intelligence (knowledge, agents, research, artifacts) ────────────

export type KnowledgeRecord = {
  id: number; subject: string; content: string;
  category: "fact" | "constraint" | "hypothesis" | "proposal" | "decision" | "preference";
  source_type: string; source_ref: string; status: "proposed" | "accepted" | "rejected" | "superseded";
  authority: "inferred" | "source_supported" | "user_stated" | "user_confirmed";
  verified: boolean; supersedes_id: number | null; conflicts_with_id: number | null; reason: string; created_by: string; revision: number;
};
export type KnowledgeList = { revision: number; records: KnowledgeRecord[] };
export type KnowledgeOp = { op: "add" | "revise" | "accept" | "reject"; subject?: string; content?: string; category?: string; source_type?: string; reason?: string; target_id?: number; authority?: string };

export const listKnowledge = (projectId: number, status?: string) => api<KnowledgeList>(`/projects/${projectId}/knowledge${status ? `?status=${status}` : ""}`);
export const patchKnowledge = (projectId: number, baseRevision: number, ops: KnowledgeOp[], summary = "") =>
  api<{ revision: number; records: KnowledgeRecord[] }>(`/projects/${projectId}/knowledge/patch`, { method: "POST", body: JSON.stringify({ base_revision: baseRevision, ops, summary }) });
export const knowledgeHistory = (projectId: number, recordId: number) => api<KnowledgeRecord[]>(`/projects/${projectId}/knowledge/${recordId}/history`);

export type AgentRole = { role: string; label: string; kind: "chat" | "vision" | "embedding"; provider: string; model: string; enabled: boolean; mode: "off" | "shadow" | "apply"; options: Record<string, unknown>; default_provider: string; default_model: string; default_mode: "off" | "shadow" | "apply"; default_prompt: string };
export const listAgentSettings = () => api<{ roles: AgentRole[] }>("/agent-settings");
export const saveAgentSetting = (role: string, body: { provider: string; model: string; enabled: boolean; mode: string; options: Record<string, unknown> }) =>
  api<AgentRole>(`/agent-settings/${role}`, { method: "PUT", body: JSON.stringify(body) });
export const resetAgentSetting = (role: string) => api<{ ok: boolean }>(`/agent-settings/${role}`, { method: "DELETE" });
export type ShadowReport = { counts: { already_known: number; new: number; conflicts: number; revisions: number }; total: number };
export const getShadowReport = (projectId: number) => api<ShadowReport>(`/projects/${projectId}/knowledge-shadow`);
export const getFeatures = () => api<{ chat_first_workspace: boolean; artifacts: boolean; research: boolean }>("/features");

export type JobOut = { id: number; kind: string; status: "queued" | "running" | "succeeded" | "failed" | "dead" | "cancelled" | "superseded" | "awaiting_approval"; attempts: number; error: string; result: Record<string, unknown>; created_at: string; updated_at: string };
export const listJobs = (projectId: number) => api<JobOut[]>(`/projects/${projectId}/jobs`);
export const approveJob = (projectId: number, jobId: number) => api<{ approved: boolean }>(`/projects/${projectId}/jobs/${jobId}/approve`, { method: "POST" });
export const rejectJob = (projectId: number, jobId: number) => api<{ rejected: boolean }>(`/projects/${projectId}/jobs/${jobId}/reject`, { method: "POST" });
export const retryJob = (projectId: number, jobId: number) => api<JobOut>(`/projects/${projectId}/jobs/${jobId}/retry`, { method: "POST" });
export type AgentEvent = { id: number; type: string; payload: Record<string, unknown>; created_at: string };
export const replayEvents = (projectId: number, after: number) => api<{ events: AgentEvent[]; last_id: number }>(`/projects/${projectId}/agent-events?after=${after}`);

export type SourceStatus = { source_id: number; state: "pending" | "processing" | "ready" | "partial" | "failed"; pages: { page: number; status: string; method: string; error: string }[]; failed_pages: number[]; pending_pages: number[]; pages_done: number; pages_total: number };
export const getSourceStatus = (projectId: number, sourceId: number) => api<SourceStatus>(`/projects/${projectId}/sources/${sourceId}/status`);
export const reprocessSource = (projectId: number, sourceId: number, pages?: number[]) => api<{ job_id: number | null }>(`/projects/${projectId}/sources/${sourceId}/reprocess`, { method: "POST", body: JSON.stringify({ pages: pages || [] }) });

export type ResearchNote = { id: number; question: string; status: string; summary: string; findings: { claim: string; source_ids: number[]; confidence: string; evidence: string[] }[]; sources: { id: number; url: string; title: string; snippet: string; evidence_type: string; retrieved_at: string }[]; contradictions: { topic: string; source_ids: number[] }[]; gaps: string[]; implications: string[]; unsupported: string[]; researched_on: string; status_note: string };
export const listResearch = (projectId: number) => api<ResearchNote[]>(`/projects/${projectId}/research`);
export const requestResearch = (projectId: number, question: string, scope = "") => api<{ job_id: number | null; status: string }>(`/projects/${projectId}/research`, { method: "POST", body: JSON.stringify({ question, scope }) });
export type SearchHit = { id: number; score: number; collection: string; ref_type: string; ref_id: number; kind: string; page: number | null; authority: string; content: string };
export const searchProject = (projectId: number, query: string) => api<{ results: SearchHit[] }>(`/projects/${projectId}/search`, { method: "POST", body: JSON.stringify({ query }) });

export type ArtifactStatus = "exploring" | "drafting" | "internal_review" | "user_review" | "approved" | "superseded";
export type ArtifactSection = { id: string; title: string; body: string; status: "draft" | "accepted" };
export type ArtifactCritiqueOut = { id: number; version: number; verdict: string; status: string; issues: { severity: string; dimension: string; rationale: string; suggestion: string; stance?: string; note?: string }[]; missing_evidence: string[] };
export type ArtifactOut = { id: number; kind: string; title: string; status: ArtifactStatus; direction_group: string; version: number; stale: boolean; stale_reason: string; decision_reason: string; created_by: string; updated_at: string; sections?: ArtifactSection[]; critiques?: ArtifactCritiqueOut[] };
export const listArtifacts = (projectId: number) => api<ArtifactOut[]>(`/projects/${projectId}/artifacts`);
export const getArtifact = (projectId: number, id: number) => api<ArtifactOut>(`/projects/${projectId}/artifacts/${id}`);
export const generateArtifacts = (projectId: number, body: { kind: string; instructions: string; count: number }) => api<{ job_id: number | null }>(`/projects/${projectId}/artifacts/generate`, { method: "POST", body: JSON.stringify(body) });
export const editArtifactSection = (projectId: number, id: number, sectionId: string, body: string, baseVersion: number) => api<ArtifactOut>(`/projects/${projectId}/artifacts/${id}/sections/${sectionId}`, { method: "PATCH", body: JSON.stringify({ body, base_version: baseVersion }) });
export const acceptArtifactSection = (projectId: number, id: number, sectionId: string, baseVersion: number, accepted = true) => api<ArtifactOut>(`/projects/${projectId}/artifacts/${id}/sections/${sectionId}/accept`, { method: "POST", body: JSON.stringify({ base_version: baseVersion, accepted }) });
export const transitionArtifact = (projectId: number, id: number, to: ArtifactStatus) => api<ArtifactOut>(`/projects/${projectId}/artifacts/${id}/transition`, { method: "POST", body: JSON.stringify({ to }) });
export const approveArtifact = (projectId: number, id: number, body: { reason: string; set_aside?: { artifact_id: number; reason: string }[]; override?: boolean }) => api<ArtifactOut>(`/projects/${projectId}/artifacts/${id}/approve`, { method: "POST", body: JSON.stringify(body) });
export const acknowledgeArtifact = (projectId: number, id: number) => api<ArtifactOut>(`/projects/${projectId}/artifacts/${id}/acknowledge`, { method: "POST" });
export const requestArtifactReview = (projectId: number, id: number) => api<{ job_id: number | null }>(`/projects/${projectId}/artifacts/${id}/review`, { method: "POST" });
