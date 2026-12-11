from datetime import datetime
from typing import Literal
from pydantic import BaseModel, EmailStr, Field

class UserCreate(BaseModel):
    email: EmailStr
    name: str = ""
    password: str = Field(min_length=8)

class UserOut(BaseModel):
    id: int
    email: EmailStr
    name: str
    class Config:
        from_attributes = True

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

class ProviderKeyCreate(BaseModel):
    provider: str
    api_key: str
    label: str = ""
    default_model: str = ""
    is_default: bool = False

class ProviderKeyOut(BaseModel):
    id: int
    provider: str
    label: str
    default_model: str
    is_default: bool
    class Config:
        from_attributes = True

class ModelInfo(BaseModel):
    provider: str
    model: str
    label: str
    good_for: list[str]
    supports_image_gen: bool = False

class OpenRouterModelInfo(BaseModel):
    id: str
    name: str
    vendor: str
    description: str = ""
    context_length: int = 0
    max_completion_tokens: int = 0
    input_modalities: list[str] = []
    output_modalities: list[str] = []
    supports_tools: bool = False
    supports_reasoning: bool = False
    is_free: bool = False
    prompt_price_per_m: float = 0.0
    completion_price_per_m: float = 0.0

class ProjectCreate(BaseModel):
    name: str
    project_type: str = "hotel"
    market: str = ""
    client_name: str = ""
    operator_name: str = ""
    stage: str = "strategy"
    org_id: int | None = None
    style_profile_id: int | None = None
    template_id: int | None = None

class ProjectOut(BaseModel):
    can_edit: bool = True
    id: int
    name: str
    project_type: str
    market: str
    client_name: str
    operator_name: str
    stage: str
    status: str
    org_id: int | None = None
    style_profile_id: int | None = None
    class Config:
        from_attributes = True

class BriefUpsert(BaseModel):
    content_markdown: str
    content_json: dict = {}

class BriefOut(BaseModel):
    id: int
    project_id: int
    content_markdown: str
    content_json: str | dict
    version: int
    class Config:
        from_attributes = True

class BriefVersionOut(BaseModel):
    id: int
    brief_id: int
    version: int
    content_markdown: str
    content_json: str | dict
    source: str = "manual"
    created_at: datetime
    class Config:
        from_attributes = True

class WorkflowStepOut(BaseModel):
    id: int
    step_key: str
    label: str
    status: str
    order_index: int
    assignee_id: int | None = None
    assignee_name: str = ""
    due_date: str = ""
    class Config:
        from_attributes = True


class WorkflowStepPlan(BaseModel):
    """Partial update: only fields that are sent are changed; null clears."""
    assignee_id: int | None = None
    due_date: str | None = None


class ProjectMemberOut(BaseModel):
    id: int
    name: str
    email: str


class OutputCommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class OutputCommentOut(BaseModel):
    id: int
    output_document_id: int
    user_id: int
    author: str
    body: str
    created_at: datetime

class WorkflowStepUpdate(BaseModel):
    status: str

class WorkflowStepCreate(BaseModel):
    step_key: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=255)

class WorkflowStepReorder(BaseModel):
    step_keys: list[str]

class ChatRequest(BaseModel):
    message: str
    provider: str = "auto"
    model: str = "auto"
    agent: str = "brand_strategist"
    workflow_step: str = "intake"
    thread_id: int = 0

class MultimodalAttachment(BaseModel):
    type: str  # "image" or "file"
    mime_type: str
    data: str  # base64-encoded data

class MultimodalChatRequest(BaseModel):
    message: str = ""
    provider: str = "auto"
    model: str = "auto"
    agent: str = "brand_strategist"
    workflow_step: str = "intake"
    thread_id: int = 0
    attachments: list[MultimodalAttachment] = []

class ChatResponse(BaseModel):
    response: str
    provider: str
    model: str
    agent: str
    workflow_step: str

class ChatMessageOut(BaseModel):
    id: int
    role: str
    content: str
    provider: str
    model: str
    agent: str
    workflow_step: str
    thread_id: int = 0
    class Config:
        from_attributes = True

class ChatThreadOut(BaseModel):
    id: int
    project_id: int
    workflow_step: str
    title: str
    is_archived: bool
    message_count: int = 0
    created_at: datetime
    updated_at: datetime
    class Config:
        from_attributes = True

class ChatThreadCreate(BaseModel):
    workflow_step: str = "intake"
    title: str = "New Chat"

class OutputCreate(BaseModel):
    title: str
    output_type: str = "general"
    content_markdown: str
    content_json: dict = {}
    agent_id: str = ""
    model_id: str = ""

class OutputOut(BaseModel):
    id: int
    project_id: int
    title: str
    output_type: str
    content_markdown: str
    content_json: str | dict
    status: str
    version: int
    agent_id: str
    model_id: str
    class Config:
        from_attributes = True

class OutputStatusUpdate(BaseModel):
    status: str

class CritiqueOut(BaseModel):
    id: int
    output_document_id: int
    content_markdown: str
    scores_json: str | dict
    class Config:
        from_attributes = True


class OutputVersionOut(BaseModel):
    id: int
    output_document_id: int
    version: int
    content_markdown: str
    created_at: datetime
    class Config:
        from_attributes = True

class OutputUpdate(BaseModel):
    title: str = ""
    content_markdown: str
    content_json: dict = {}


class SourceMaterialCreate(BaseModel):
    title: str
    source_type: str = "text"
    content: str = ""
    url: str = ""

class SourceMaterialOut(BaseModel):
    id: int
    project_id: int
    title: str
    source_type: str
    content: str
    url: str
    file_path: str = ""
    mime_type: str = ""
    file_size: int = 0
    class Config:
        from_attributes = True


class FeedbackItemCreate(BaseModel):
    output_document_id: int | None = None
    stakeholder: str = ""
    feedback_text: str
    severity: str = "normal"
    status: str = "open"

class FeedbackItemOut(BaseModel):
    id: int
    project_id: int
    output_document_id: int | None
    stakeholder: str
    feedback_text: str
    severity: str
    status: str
    action: str = "comment"
    created_at: datetime
    class Config:
        from_attributes = True

class FeedbackItemUpdate(BaseModel):
    status: str = ""


class DecisionCreate(BaseModel):
    decision: str
    rationale: str = ""
    linked_output_ids: list[int] = []

class DecisionOut(BaseModel):
    id: int
    project_id: int
    decision: str
    rationale: str
    linked_output_ids: str | list
    created_at: datetime
    class Config:
        from_attributes = True


class ExportJobOut(BaseModel):
    id: int
    project_id: int
    export_type: str
    status: str
    file_reference: str
    created_at: datetime
    class Config:
        from_attributes = True


class AuditLogOut(BaseModel):
    id: int
    user_id: int | None
    action: str
    resource_type: str
    resource_id: int | None
    details_json: str | dict
    ip_address: str
    status_code: int
    created_at: datetime
    class Config:
        from_attributes = True


class PaginatedAuditLogs(BaseModel):
    items: list[AuditLogOut]
    total: int
    page: int
    page_size: int


class UsageRecordOut(BaseModel):
    id: int
    user_id: int
    project_id: int | None
    provider: str
    model: str
    agent: str
    workflow_step: str
    input_tokens: int
    output_tokens: int
    cost_estimate: float  # dollars (storage is micro-cents; router converts)
    created_at: datetime
    class Config:
        from_attributes = True


class UsageStatsOut(BaseModel):
    total_requests: int
    total_input_tokens: int
    total_output_tokens: int
    total_cost_estimate: float
    by_provider: dict[str, dict]
    by_model: dict[str, dict]
    by_day: dict[str, dict]


# ─── Phase 14: Team / Agency ─────────────────────────────────────────────

class OrganizationCreate(BaseModel):
    name: str
    slug: str = ""

class OrganizationBrandingUpdate(BaseModel):
    primary_color: str = "#242321"
    secondary_color: str = "#F6F1EA"
    portal_welcome_message: str = "Welcome to your project review."

class OrganizationOut(BaseModel):
    can_manage: bool = True
    id: int
    name: str
    slug: str
    logo_url: str = ""
    primary_color: str = "#242321"
    secondary_color: str = "#F6F1EA"
    portal_welcome_message: str = ""
    created_at: datetime
    class Config:
        from_attributes = True

class OrgMemberAdd(BaseModel):
    email: EmailStr
    role: str = "member"  # owner, admin, member, viewer

class OrgMemberOut(BaseModel):
    id: int
    org_id: int
    user_id: int
    role: str
    email: str = ""
    name: str = ""
    created_at: datetime
    class Config:
        from_attributes = True

class OrgMemberUpdate(BaseModel):
    role: str

class ClientAccessCreate(BaseModel):
    email: str = ""
    role: Literal["viewer", "commenter"] = "viewer"
    expires_days: int | None = Field(default=None, ge=1, le=365)

class ClientAccessOut(BaseModel):
    id: int
    project_id: int
    email: str
    token: str
    role: str
    created_at: datetime
    expires_at: datetime | None = None
    class Config:
        from_attributes = True

class ClientFeedbackCreate(BaseModel):
    feedback_text: str = ""
    stakeholder: str = "Client"
    output_document_id: int | None = None
    action: str = "comment"
    signature_text: str = ""

class ClientSignatureRequest(BaseModel):
    signer_name: str
    signer_email: str = ""
    signature_text: str
    comment: str = ""
    agreed: bool = False

class PresentationSlideOut(BaseModel):
    id: int
    project_id: int
    output_document_id: int | None
    slide_index: int
    title: str
    content: str
    narration: str
    slide_type: str
    class Config:
        from_attributes = True

class ApprovalAction(BaseModel):
    comment: str = ""

class ApprovalRecordOut(BaseModel):
    id: int
    output_document_id: int
    user_id: int
    action: str
    comment: str
    user_name: str = ""
    signature_text: str = ""
    signer_name: str = ""
    signer_email: str = ""
    signer_ip: str = ""
    client_access_id: int | None = None
    stage: str = "draft"
    created_at: datetime
    class Config:
        from_attributes = True

class StyleProfileCreate(BaseModel):
    name: str
    font: str = "Georgia"
    accent: str = "#1a1a1a"
    grid: str = "12-column"
    margin: int = 48

class StyleProfileOut(BaseModel):
    id: int
    org_id: int
    name: str
    font: str
    accent: str
    grid: str
    margin: int
    class Config:
        from_attributes = True

class ProjectTemplateCreate(BaseModel):
    name: str
    project_type: str = "hotel"
    workflow_steps: list[dict] = []
    brief_template: dict = {}

class ProjectTemplateOut(BaseModel):
    id: int
    org_id: int | None
    name: str
    project_type: str
    workflow_steps_json: str | list
    brief_template_json: str | dict
    class Config:
        from_attributes = True

class CritiqueRequest(BaseModel):
    provider: str = ""
    model: str = ""
    mode: str = "red_team"  # red_team or internal


# ── Intent classification ────────────────────────────────────────────────────

class IntentClassifyRequest(BaseModel):
    message: str
    current_step: str = ""

class IntentClassifyOut(BaseModel):
    agent: str
    workflow_step: str
    method: str  # "keywords", "llm", "fallback"


# ── Ask AI on selected text ──────────────────────────────────────────────────

class AskAIRequest(BaseModel):
    selected_text: str
    instruction: str = ""  # e.g. "improve", "expand", "critique"
    output_type: str = ""
    project_type: str = "hotel"

class AskAIOut(BaseModel):
    response: str


# ── Prompt template management ───────────────────────────────────────────────

class PromptTemplateCreate(BaseModel):
    name: str
    key: str
    content: str

class PromptTemplateUpdate(BaseModel):
    name: str | None = None
    content: str | None = None
    is_active: bool | None = None

class PromptTemplateOut(BaseModel):
    id: int
    user_id: int
    name: str
    key: str
    version: int
    content: str
    is_active: bool
    created_at: datetime
    class Config:
        from_attributes = True
