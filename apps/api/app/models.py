from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, inspect as sa_inspect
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
