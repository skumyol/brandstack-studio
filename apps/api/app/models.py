from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, inspect as sa_inspect, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base, engine

class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    slug: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    logo_url: Mapped[str] = mapped_column(String(512), default="")
    primary_color: Mapped[str] = mapped_column(String(16), default="#242321")
    secondary_color: Mapped[str] = mapped_column(String(16), default="#F6F1EA")
    portal_welcome_message: Mapped[str] = mapped_column(Text, default="Welcome to your project review.")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    members = relationship("OrgMember", back_populates="org", cascade="all, delete-orphan")
    style_profiles = relationship("StyleProfile", back_populates="org", cascade="all, delete-orphan")
    templates = relationship("ProjectTemplate", back_populates="org", cascade="all, delete-orphan")

class OrgMember(Base):
    __tablename__ = "org_members"
    __table_args__ = (UniqueConstraint("org_id", "user_id", name="uq_org_user"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(32), default="member")  # owner, admin, member, viewer
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    org = relationship("Organization", back_populates="members")
    user = relationship("User", back_populates="org_memberships")

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    provider_keys = relationship("ProviderKey", back_populates="user", cascade="all, delete-orphan")
    projects = relationship("Project", back_populates="owner", cascade="all, delete-orphan")
    org_memberships = relationship("OrgMember", back_populates="user", cascade="all, delete-orphan")

class ProviderKey(Base):
    __tablename__ = "provider_keys"
    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_user_provider"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    provider: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(255), default="")
    encrypted_api_key: Mapped[str] = mapped_column(Text)
    default_model: Mapped[str] = mapped_column(String(255), default="")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    user = relationship("User", back_populates="provider_keys")

class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    project_type: Mapped[str] = mapped_column(String(64), default="hotel")
    market: Mapped[str] = mapped_column(String(255), default="")
    client_name: Mapped[str] = mapped_column(String(255), default="")
    operator_name: Mapped[str] = mapped_column(String(255), default="")
    stage: Mapped[str] = mapped_column(String(64), default="strategy")
    status: Mapped[str] = mapped_column(String(64), default="active")
    style_profile_id: Mapped[int] = mapped_column(ForeignKey("style_profiles.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    owner = relationship("User", back_populates="projects")
    brief = relationship("ProjectBrief", back_populates="project", uselist=False, cascade="all, delete-orphan")
    workflow_steps = relationship("WorkflowStep", back_populates="project", cascade="all, delete-orphan")
    chat_messages = relationship("ChatMessage", back_populates="project", cascade="all, delete-orphan")
    outputs = relationship("OutputDocument", back_populates="project", cascade="all, delete-orphan")
    client_access_links = relationship("ClientAccess", back_populates="project", cascade="all, delete-orphan")

class ProjectBrief(Base):
    __tablename__ = "project_briefs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), unique=True)
    content_markdown: Mapped[str] = mapped_column(Text, default="")
    content_json: Mapped[str] = mapped_column(Text, default="{}")
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    project = relationship("Project", back_populates="brief")
    versions = relationship("BriefVersion", back_populates="brief", cascade="all, delete-orphan")


class BriefVersion(Base):
    __tablename__ = "brief_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brief_id: Mapped[int] = mapped_column(ForeignKey("project_briefs.id"), index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=True, index=True)
    version: Mapped[int] = mapped_column(Integer)
    content_markdown: Mapped[str] = mapped_column(Text, default="")
    content_json: Mapped[str] = mapped_column(Text, default="{}")
    source: Mapped[str] = mapped_column(String(32), default="manual")  # manual, auto_extract, import
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    brief = relationship("ProjectBrief", back_populates="versions")

class WorkflowStep(Base):
    __tablename__ = "workflow_steps"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    step_key: Mapped[str] = mapped_column(String(128))
    label: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(64), default="not_started")
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # Planning: who owns the step and when it is due (ISO date "YYYY-MM-DD", "" = none)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    due_date: Mapped[str] = mapped_column(String(10), default="")
    project = relationship("Project", back_populates="workflow_steps")
    assignee = relationship("User", foreign_keys=[assignee_id])

    @property
    def assignee_name(self) -> str:
        return (self.assignee.name or self.assignee.email) if self.assignee else ""

class ChatThread(Base):
    __tablename__ = "chat_threads"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    workflow_step: Mapped[str] = mapped_column(String(128), default="intake")
    title: Mapped[str] = mapped_column(String(255), default="New Chat")
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(32))
    content: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(64), default="mock")
    model: Mapped[str] = mapped_column(String(255), default="mock-brandstack")
    agent: Mapped[str] = mapped_column(String(128), default="brand_strategist")
    workflow_step: Mapped[str] = mapped_column(String(128), default="intake")
    thread_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    project = relationship("Project", back_populates="chat_messages")

class OutputDocument(Base):
    __tablename__ = "output_documents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    output_type: Mapped[str] = mapped_column(String(128), default="general")
    content_markdown: Mapped[str] = mapped_column(Text)
    content_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(64), default="draft")
    version: Mapped[int] = mapped_column(Integer, default=1)
    agent_id: Mapped[str] = mapped_column(String(128), default="")
    model_id: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    project = relationship("Project", back_populates="outputs")
    critiques = relationship("Critique", back_populates="output", cascade="all, delete-orphan")
    versions = relationship("OutputVersion", back_populates="output_document", cascade="all, delete-orphan")
    comments = relationship("OutputComment", cascade="all, delete-orphan")

class PresentationSlide(Base):
    __tablename__ = "presentation_slides"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    output_document_id: Mapped[int] = mapped_column(ForeignKey("output_documents.id"), nullable=True, index=True)
    slide_index: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str] = mapped_column(String(255), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    narration: Mapped[str] = mapped_column(Text, default="")
    slide_type: Mapped[str] = mapped_column(String(64), default="output")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Critique(Base):
    __tablename__ = "critiques"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    output_document_id: Mapped[int] = mapped_column(ForeignKey("output_documents.id"), index=True)
    content_markdown: Mapped[str] = mapped_column(Text)
    scores_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    output = relationship("OutputDocument", back_populates="critiques")


class OutputVersion(Base):
    __tablename__ = "output_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    output_document_id: Mapped[int] = mapped_column(ForeignKey("output_documents.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    content_markdown: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    output_document = relationship("OutputDocument", back_populates="versions")


class SourceMaterial(Base):
    __tablename__ = "source_materials"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    source_type: Mapped[str] = mapped_column(String(64), default="text")
    content: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String(2048), default="")
    file_path: Mapped[str] = mapped_column(String(512), default="")
    mime_type: Mapped[str] = mapped_column(String(128), default="")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class FeedbackItem(Base):
    __tablename__ = "feedback_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    output_document_id: Mapped[int] = mapped_column(ForeignKey("output_documents.id"), nullable=True, index=True)
    stakeholder: Mapped[str] = mapped_column(String(255), default="")
    feedback_text: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(32), default="normal")
    status: Mapped[str] = mapped_column(String(32), default="open")
    action: Mapped[str] = mapped_column(String(32), default="comment")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DecisionLog(Base):
    __tablename__ = "decision_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    decision: Mapped[str] = mapped_column(String(500))
    rationale: Mapped[str] = mapped_column(Text, default="")
    linked_output_ids: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ExportJob(Base):
    __tablename__ = "export_jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    export_type: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="completed")
    file_reference: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(255))
    resource_type: Mapped[str] = mapped_column(String(64), default="")
    resource_id: Mapped[int] = mapped_column(Integer, nullable=True)
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    ip_address: Mapped[str] = mapped_column(String(64), default="")
    status_code: Mapped[int] = mapped_column(Integer, default=200)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class UsageRecord(Base):
    __tablename__ = "usage_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    project_id: Mapped[int] = mapped_column(Integer, nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(255))
    agent: Mapped[str] = mapped_column(String(128), default="")
    workflow_step: Mapped[str] = mapped_column(String(128), default="")
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_estimate: Mapped[float] = mapped_column(Integer, default=0)  # in micro-cents (1/100,000 of a cent)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class OutputEmbedding(Base):
    __tablename__ = "output_embeddings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    output_document_id: Mapped[int] = mapped_column(ForeignKey("output_documents.id"), index=True)
    embedding: Mapped[str] = mapped_column(Text)  # JSON array of floats
    model: Mapped[str] = mapped_column(String(255), default="text-embedding-3-small")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ApprovalRecord(Base):
    __tablename__ = "approval_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    output_document_id: Mapped[int] = mapped_column(ForeignKey("output_documents.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(32))  # submitted, reviewed, approved, rejected
    comment: Mapped[str] = mapped_column(Text, default="")
    signature_text: Mapped[str] = mapped_column(String(255), default="")
    signer_name: Mapped[str] = mapped_column(String(255), default="")
    signer_email: Mapped[str] = mapped_column(String(255), default="")
    signer_ip: Mapped[str] = mapped_column(String(64), default="")
    client_access_id: Mapped[int] = mapped_column(ForeignKey("client_access.id"), nullable=True, index=True)
    stage: Mapped[str] = mapped_column(String(32), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ClientAccess(Base):
    __tablename__ = "client_access"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    email: Mapped[str] = mapped_column(String(255), default="")
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(32), default="viewer")  # viewer, commenter
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    project = relationship("Project", back_populates="client_access_links")


class OutputComment(Base):
    """Internal studio comment on an output (never shown to clients)."""
    __tablename__ = "output_comments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    output_document_id: Mapped[int] = mapped_column(ForeignKey("output_documents.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    user = relationship("User")


class StyleProfile(Base):
    __tablename__ = "style_profiles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    font: Mapped[str] = mapped_column(String(128), default="Georgia")
    accent: Mapped[str] = mapped_column(String(16), default="#1a1a1a")
    grid: Mapped[str] = mapped_column(String(64), default="12-column")
    margin: Mapped[int] = mapped_column(Integer, default=48)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    org = relationship("Organization", back_populates="style_profiles")


class ProjectTemplate(Base):
    __tablename__ = "project_templates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    project_type: Mapped[str] = mapped_column(String(64), default="hotel")
    workflow_steps_json: Mapped[str] = mapped_column(Text, default="[]")
    brief_template_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    org = relationship("Organization", back_populates="templates")


class SkillMutationLog(Base):
    __tablename__ = "skill_mutation_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    project_id: Mapped[int] = mapped_column(Integer, nullable=True, index=True)
    skill_name: Mapped[str] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(32))  # created, updated, deleted
    old_content_hash: Mapped[str] = mapped_column(String(64), default="")
    new_content_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class PromptTemplate(Base):
    __tablename__ = "prompt_templates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    key: Mapped[str] = mapped_column(String(128), index=True)  # e.g. "chat_brand_strategist", "critique"
    version: Mapped[int] = mapped_column(Integer, default=1)
    content: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class InDesignCopyBack(Base):
    __tablename__ = "indesign_copy_backs"
    __table_args__ = (UniqueConstraint("user_id", "project_id", "request_id", name="uq_indesign_copy_back_request"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(128))
    payload_hash: Mapped[str] = mapped_column(String(64))
    output_id: Mapped[int] = mapped_column(ForeignKey("output_documents.id"), index=True)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_type: Mapped[str] = mapped_column(String(32), index=True)  # "output" or "source_material"
    source_id: Mapped[int] = mapped_column(Integer, index=True)
    project_id: Mapped[int] = mapped_column(Integer, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text, default="")
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    embedding: Mapped[str] = mapped_column(Text, default="")  # JSON array of floats
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# ── Project intelligence (BrandStack 2.0) ─────────────────────────────────────
# These tables are created by Alembic migrations, not by the legacy inline
# bootstrap in main.py. See app/db/migrations.py.

class KnowledgeRecord(Base):
    """One piece of project knowledge with provenance, status and revision links.

    Records are never deleted when the project changes direction: a revised
    value supersedes the old one and the old record stays recoverable.
    """
    __tablename__ = "knowledge_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    subject: Mapped[str] = mapped_column(String(128), index=True)  # brief field key or topic, e.g. "positioning"
    content: Mapped[str] = mapped_column(Text, default="")
    # fact | constraint | hypothesis | proposal | decision | preference
    category: Mapped[str] = mapped_column(String(32), default="fact")
    # user_message | document | research | agent_inference | manual | brief_import
    source_type: Mapped[str] = mapped_column(String(32), default="manual")
    source_ref: Mapped[str] = mapped_column(Text, default="{}")  # JSON: message id, source id + page, URL, ...
    # proposed | accepted | rejected | superseded
    status: Mapped[str] = mapped_column(String(16), default="proposed", index=True)
    # user_confirmed | user_stated | source_supported | inferred
    authority: Mapped[str] = mapped_column(String(24), default="inferred")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    supersedes_id: Mapped[int] = mapped_column(ForeignKey("knowledge_records.id"), nullable=True, index=True)
    conflicts_with_id: Mapped[int] = mapped_column(ForeignKey("knowledge_records.id"), nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="")  # why this was revised / rejected
    created_by: Mapped[str] = mapped_column(String(64), default="user")  # user | memory_curator | source_analyst | ...
    revision: Mapped[int] = mapped_column(Integer, default=0)  # project revision at creation
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ProjectRevision(Base):
    """Monotonic per-project revision counter. Workers read a revision, return
    proposals against it, and the commit is refused if the project moved on."""
    __tablename__ = "project_revisions"
    __table_args__ = (UniqueConstraint("project_id", "revision", name="uq_project_revision"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    actor: Mapped[str] = mapped_column(String(64), default="user")
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AgentRoleSetting(Base):
    """Per-user model/provider choice for each agent role (admin panel)."""
    __tablename__ = "agent_role_settings"
    __table_args__ = (UniqueConstraint("user_id", "role", name="uq_agent_role_user"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(48))
    provider: Mapped[str] = mapped_column(String(32), default="auto")
    model: Mapped[str] = mapped_column(String(128), default="auto")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # off | shadow | apply  (workers that mutate project state)
    mode: Mapped[str] = mapped_column(String(16), default="shadow")
    options_json: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Job(Base):
    """Durable background job. The table is the queue: it survives restarts and
    is retried with backoff. Move to Postgres + SKIP LOCKED/pgmq later."""
    __tablename__ = "jobs"
    # One running job per project, enforced by the DB so parallel workers or
    # replicas cannot both claim a project's queued work.
    __table_args__ = (Index("uq_jobs_one_running_per_project", "project_id", unique=True,
                            sqlite_where=text("status = 'running'"),
                            postgresql_where=text("status = 'running'")),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(64), index=True)
    payload: Mapped[str] = mapped_column(Text, default="{}")
    idempotency_key: Mapped[str] = mapped_column(String(190), unique=True, nullable=True)
    # queued | running | succeeded | failed | dead | cancelled | superseded
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    run_after: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    locked_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    base_revision: Mapped[int] = mapped_column(Integer, default=0)
    timeout_sec: Mapped[int] = mapped_column(Integer, default=120)
    result: Mapped[str] = mapped_column(Text, default="{}")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ProjectEvent(Base):
    """Replayable event log. Clients reconnect with `after=<last id>` to catch up."""
    __tablename__ = "project_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    type: Mapped[str] = mapped_column(String(64))
    payload: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SearchChunk(Base):
    """Unified retrieval index across four collections:
    knowledge | source | conversation | artifact. Embedding identity is stored
    per row so vectors from different models are never compared."""
    __tablename__ = "search_chunks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    collection: Mapped[str] = mapped_column(String(16), index=True)
    ref_type: Mapped[str] = mapped_column(String(32), default="")  # knowledge_record | source | chat_message | output
    ref_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    kind: Mapped[str] = mapped_column(String(16), default="text")  # text | ocr | visual | table | summary
    page: Mapped[int] = mapped_column(Integer, nullable=True)
    locator: Mapped[str] = mapped_column(Text, default="{}")  # JSON: heading, bbox, url, ...
    content: Mapped[str] = mapped_column(Text, default="")
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    authority: Mapped[str] = mapped_column(String(24), default="inferred")
    embedding: Mapped[str] = mapped_column(Text, default="")  # JSON floats ("" = not embedded yet)
    embed_model: Mapped[str] = mapped_column(String(128), default="")
    embed_dim: Mapped[int] = mapped_column(Integer, default=0)
    index_version: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SourcePage(Base):
    """Per-page processing state so failed pages are retried without redoing the document."""
    __tablename__ = "source_pages"
    __table_args__ = (UniqueConstraint("source_id", "page", name="uq_source_page"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("source_materials.id"), index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    page: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | done | failed
    method: Mapped[str] = mapped_column(String(16), default="")  # native | vision
    error: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ResearchNote(Base):
    """A source-linked research result. Findings are evidence, never confirmed strategy."""
    __tablename__ = "research_notes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="running")  # running | done | failed
    summary: Mapped[str] = mapped_column(Text, default="")
    findings_json: Mapped[str] = mapped_column(Text, default="[]")  # [{claim, source_ids, confidence}]
    sources_json: Mapped[str] = mapped_column(Text, default="[]")  # [{id,url,title,snippet,evidence_type,retrieved_at}]
    contradictions_json: Mapped[str] = mapped_column(Text, default="[]")
    gaps_json: Mapped[str] = mapped_column(Text, default="[]")
    implications_json: Mapped[str] = mapped_column(Text, default="[]")
    unsupported_json: Mapped[str] = mapped_column(Text, default="[]")  # observations with no valid citation
    spec_json: Mapped[str] = mapped_column(Text, default="{}")  # the typed delegation that produced it
    researched_on: Mapped[str] = mapped_column(String(10), default="")  # ISO date of the research
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Artifact(Base):
    """An editable, versioned strategic deliverable (positioning, narrative, ...)."""
    __tablename__ = "artifacts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[str] = mapped_column(String(48), index=True)
    title: Mapped[str] = mapped_column(String(255))
    # exploring | drafting | internal_review | user_review | approved | superseded
    status: Mapped[str] = mapped_column(String(24), default="exploring", index=True)
    direction_group: Mapped[str] = mapped_column(String(64), default="")  # competing directions share a group
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    stale: Mapped[bool] = mapped_column(Boolean, default=False)
    stale_reason: Mapped[str] = mapped_column(Text, default="")
    decision_reason: Mapped[str] = mapped_column(Text, default="")  # why approved / why set aside
    supersedes_id: Mapped[int] = mapped_column(ForeignKey("artifacts.id"), nullable=True)
    created_by: Mapped[str] = mapped_column(String(64), default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ArtifactVersion(Base):
    __tablename__ = "artifact_versions"
    __table_args__ = (UniqueConstraint("artifact_id", "version", name="uq_artifact_version"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    artifact_id: Mapped[int] = mapped_column(ForeignKey("artifacts.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    # JSON list: [{id, title, body, status: "draft"|"accepted"}]
    sections_json: Mapped[str] = mapped_column(Text, default="[]")
    basis_json: Mapped[str] = mapped_column(Text, default="{}")  # {revision, subjects[], knowledge_ids[], research_note_ids[]}
    author: Mapped[str] = mapped_column(String(64), default="user")
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ArtifactDependency(Base):
    """An artifact depends on another artifact or on a knowledge subject."""
    __tablename__ = "artifact_dependencies"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    artifact_id: Mapped[int] = mapped_column(ForeignKey("artifacts.id"), index=True)
    depends_on_artifact_id: Mapped[int] = mapped_column(ForeignKey("artifacts.id"), nullable=True, index=True)
    depends_on_subject: Mapped[str] = mapped_column(String(128), default="", index=True)


class ArtifactCritique(Base):
    __tablename__ = "artifact_critiques"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    artifact_id: Mapped[int] = mapped_column(ForeignKey("artifacts.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    verdict: Mapped[str] = mapped_column(String(16), default="revise")  # pass | revise | block
    issues_json: Mapped[str] = mapped_column(Text, default="[]")  # [{severity, dimension, rationale, suggestion, stance, note, source}]
    missing_evidence_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(16), default="open")  # open | addressed | defended | dismissed
    surfaced: Mapped[bool] = mapped_column(Boolean, default=False)  # shown to the user?
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
