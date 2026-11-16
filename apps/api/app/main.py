import os
import time
import logging
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from sqlalchemy import inspect as sa_inspect, text
from app.core.config import get_settings
from app.db.session import Base, engine, SessionLocal
from app.routers import auth, chat, chat_stream, exports, models, outputs, project_data, projects, provider_keys, audit, usage, organizations, client_access, style_profiles, templates, hermes, intent, prompt_templates, presentation, planning, indesign, knowledge, agents, artifacts

logging.basicConfig(
    level=logging.INFO,
    format="\033[2m%(asctime)s\033[0m %(levelname)-7s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("brandstack")

settings = get_settings()
from app.db.migrations import legacy_tables, upgrade_to_head
# Legacy tables are bootstrapped here; everything new ships as an Alembic revision.
Base.metadata.create_all(bind=engine, tables=legacy_tables(Base.metadata))

# Lightweight migration: add thread_id column to chat_messages if missing
with engine.connect() as conn:
    inspector = sa_inspect(conn)
    if "chat_messages" in inspector.get_table_names():
        columns = [c["name"] for c in inspector.get_columns("chat_messages")]
        if "thread_id" not in columns:
            conn.execute(text("ALTER TABLE chat_messages ADD COLUMN thread_id INTEGER DEFAULT 0"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chat_messages_thread_id ON chat_messages (thread_id)"))
            conn.commit()
            log.info("Migration: added thread_id column to chat_messages")

        # Migration: add org_id and style_profile_id columns to projects
        project_columns = [c["name"] for c in inspector.get_columns("projects")]
        if "org_id" not in project_columns:
            conn.execute(text("ALTER TABLE projects ADD COLUMN org_id INTEGER REFERENCES organizations(id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_projects_org_id ON projects (org_id)"))
            log.info("Migration: added org_id column to projects")
        if "style_profile_id" not in project_columns:
            conn.execute(text("ALTER TABLE projects ADD COLUMN style_profile_id INTEGER REFERENCES style_profiles(id)"))
            log.info("Migration: added style_profile_id column to projects")
        conn.commit()

        # Migration: add file_path, mime_type, file_size columns to source_materials
        if "source_materials" in inspector.get_table_names():
            sm_columns = [c["name"] for c in inspector.get_columns("source_materials")]
            if "file_path" not in sm_columns:
                conn.execute(text("ALTER TABLE source_materials ADD COLUMN file_path VARCHAR(512) DEFAULT ''"))
                log.info("Migration: added file_path column to source_materials")
            if "mime_type" not in sm_columns:
                conn.execute(text("ALTER TABLE source_materials ADD COLUMN mime_type VARCHAR(128) DEFAULT ''"))
                log.info("Migration: added mime_type column to source_materials")
            if "file_size" not in sm_columns:
                conn.execute(text("ALTER TABLE source_materials ADD COLUMN file_size INTEGER DEFAULT 0"))
                log.info("Migration: added file_size column to source_materials")
            conn.commit()

        # Migration: update brief_versions table — add project_id, drop brief_id and source
        if "brief_versions" in inspector.get_table_names():
            bv_columns = [c["name"] for c in inspector.get_columns("brief_versions")]
            if "project_id" not in bv_columns:
                conn.execute(text("ALTER TABLE brief_versions ADD COLUMN project_id INTEGER REFERENCES projects(id)"))
                # Backfill project_id from brief_id → project_briefs.project_id
                conn.execute(text(
                    "UPDATE brief_versions SET project_id = (SELECT pb.project_id FROM project_briefs pb WHERE pb.id = brief_versions.brief_id)"
                ))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_brief_versions_project_id ON brief_versions (project_id)"))
                log.info("Migration: added project_id column to brief_versions")
            conn.commit()

        # Migration: add Phase 23 client-experience columns
        org_columns = [c["name"] for c in inspector.get_columns("organizations")]
        for column, definition in [("logo_url", "VARCHAR(512) DEFAULT ''"), ("primary_color", "VARCHAR(16) DEFAULT '#242321'"), ("secondary_color", "VARCHAR(16) DEFAULT '#F6F1EA'"), ("portal_welcome_message", "TEXT DEFAULT 'Welcome to your project review.'")]:
            if column not in org_columns:
                conn.execute(text(f"ALTER TABLE organizations ADD COLUMN {column} {definition}"))
        feedback_columns = [c["name"] for c in inspector.get_columns("feedback_items")]
        if "action" not in feedback_columns:
            conn.execute(text("ALTER TABLE feedback_items ADD COLUMN action VARCHAR(32) DEFAULT 'comment'"))
        approval_columns = [c["name"] for c in inspector.get_columns("approval_records")]
        for column, definition in [("signature_text", "VARCHAR(255) DEFAULT ''"), ("signer_name", "VARCHAR(255) DEFAULT ''"), ("signer_email", "VARCHAR(255) DEFAULT ''"), ("signer_ip", "VARCHAR(64) DEFAULT ''"), ("client_access_id", "INTEGER"), ("stage", "VARCHAR(32) DEFAULT 'draft'")]:
            if column not in approval_columns:
                conn.execute(text(f"ALTER TABLE approval_records ADD COLUMN {column} {definition}"))
        conn.commit()

        # Migration: workflow step planning (owner + due date)
        step_columns = [c["name"] for c in inspector.get_columns("workflow_steps")]
        if "assignee_id" not in step_columns:
            conn.execute(text("ALTER TABLE workflow_steps ADD COLUMN assignee_id INTEGER REFERENCES users(id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_workflow_steps_assignee_id ON workflow_steps (assignee_id)"))
            log.info("Migration: added assignee_id column to workflow_steps")
        if "due_date" not in step_columns:
            conn.execute(text("ALTER TABLE workflow_steps ADD COLUMN due_date VARCHAR(10) DEFAULT ''"))
            log.info("Migration: added due_date column to workflow_steps")
        conn.commit()

        # Migration: keep automatic summaries private until recorded studio review.
        from app.services.summary_privacy import protect_legacy_summaries
        corrected = protect_legacy_summaries(conn)
        conn.commit()
        if corrected:
            log.info("Migration: returned %s automatic summaries without recorded studio review to private drafts", corrected)

        # Migration: assign orphaned messages (thread_id=0) to a thread
        orphaned = conn.execute(text(
            "SELECT DISTINCT project_id, workflow_step FROM chat_messages WHERE thread_id = 0 OR thread_id IS NULL"
        )).fetchall()
        if orphaned:
            now = datetime.now(timezone.utc).isoformat()
            for pid, step in orphaned:
                row = conn.execute(text(
                    "SELECT id FROM chat_threads WHERE project_id = :pid AND workflow_step = :step ORDER BY id LIMIT 1"
                ), {"pid": pid, "step": step}).fetchone()
                if row:
                    tid = row[0]
                else:
                    conn.execute(text(
                        "INSERT INTO chat_threads (project_id, workflow_step, title, is_archived, created_at, updated_at) "
                        "VALUES (:pid, :step, 'Imported Chat', 0, :now, :now)"
                    ), {"pid": pid, "step": step, "now": now})
                    tid = conn.execute(text("SELECT last_insert_rowid()")).scalar()
                conn.execute(text(
                    "UPDATE chat_messages SET thread_id = :tid WHERE (thread_id = 0 OR thread_id IS NULL) AND project_id = :pid AND workflow_step = :step"
                ), {"tid": tid, "pid": pid, "step": step})
            conn.commit()
            log.info(f"Migration: assigned orphaned chat messages to threads ({len(orphaned)} project/step combos)")


upgrade_to_head(engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.services.workflow_graph import init_checkpointer, close_checkpointer
    import asyncio
    from app.services import jobs as jobs_svc
    import app.services.memory_curator, app.services.source_pipeline, app.services.research, app.services.artifacts, app.services.critic  # noqa: F401  (register job handlers)
    await init_checkpointer()
    startup_context()
    stop = asyncio.Event()
    worker = asyncio.create_task(jobs_svc.worker_loop(stop)) if settings.jobs_worker_enabled else None
    yield
    stop.set()
    if worker:
        await worker
    await close_checkpointer()


app = FastAPI(title=settings.app_name, lifespan=lifespan)


from app.services.model_router import ProviderUnavailableError


@app.exception_handler(ProviderUnavailableError)
async def provider_unavailable(request: Request, error: ProviderUnavailableError):
    return JSONResponse(status_code=error.status_code, content={'detail': str(error)})


os.makedirs(settings.upload_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")
origins = [x.strip() for x in settings.cors_origins.split(",") if x.strip()]
dev_origin_regex = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$" if settings.app_env == "development" else None
app.add_middleware(CORSMiddleware, allow_origins=origins or ["http://localhost:3000"], allow_origin_regex=dev_origin_regex, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

app.include_router(auth.router)
app.include_router(provider_keys.router)
app.include_router(models.router)
app.include_router(projects.router)
app.include_router(chat.router)
app.include_router(chat_stream.router)
app.include_router(outputs.router)
app.include_router(exports.router)
app.include_router(project_data.router)
app.include_router(audit.router)
app.include_router(usage.router)
app.include_router(organizations.router)
app.include_router(client_access.router)
app.include_router(style_profiles.router)
app.include_router(templates.router)
app.include_router(hermes.router)
app.include_router(intent.router)
app.include_router(prompt_templates.router)
app.include_router(presentation.router)
app.include_router(planning.router)
app.include_router(indesign.router)
app.include_router(knowledge.router)
app.include_router(agents.router)
app.include_router(artifacts.router)

# Middleware (order matters: rate limit first, then audit)
from app.middleware import RateLimitMiddleware, AuditMiddleware
app.add_middleware(RateLimitMiddleware)
app.add_middleware(AuditMiddleware)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all API requests with method, path, status, and duration."""
    skip_paths = {"/health", "/docs", "/openapi.json", "/redoc"}
    if request.url.path in skip_paths:
        return await call_next(request)
    start = time.time()
    response = await call_next(request)
    duration_ms = (time.time() - start) * 1000
    method = request.method
    path = request.url.path
    status = response.status_code
    color = "\033[0;32m" if status < 400 else "\033[0;31m"
    reset = "\033[0m"
    log.info(f"{method:4s} {path:50s} {color}{status}{reset} {duration_ms:6.0f}ms")
    return response


def startup_context():
    """Log startup context: env, providers, models, DB."""
    print()
    print("=" * 60)
    print("  BrandStack Studio — Development Context")
    print("=" * 60)

    # Environment
    print(f"\n  App:        {settings.app_name}")
    print(f"  Env:        {os.environ.get('APP_ENV', 'development')}")
    print(f"  Database:   {os.environ.get('DATABASE_URL', 'sqlite:///./brandstack.db')}")

    # CORS
    print(f"  CORS:       {origins}")

    # API keys from env
    print("\n  API Keys (from env):")
    env_keys = {
        "OPENAI_API_KEY": "OpenAI",
        "ANTHROPIC_API_KEY": "Anthropic",
        "OPENROUTER_API_KEY": "OpenRouter",
        "NVIDIA_API_KEY": "NVIDIA",
        "NVIDIA_API_KEY_2": "NVIDIA (2nd)",
        "DEEPSEEK_API_KEY": "DeepSeek",
        "QWEN_API_KEY": "Qwen",
    }
    for env_var, label in env_keys.items():
        val = os.environ.get(env_var, "")
        if val:
            print(f"    {label:16s} ✓ {val[:8]}...{val[-4:]}")
        else:
            print(f"    {label:16s} ✗ not set")

    # Seeded provider keys from DB
    print("\n  Seeded Provider Keys (DB):")
    try:
        db = SessionLocal()
        from app.models import ProviderKey
        keys = db.query(ProviderKey).all()
        if keys:
            for k in keys:
                default_marker = " (DEFAULT)" if k.is_default else ""
                print(f"    {k.provider:16s} model={k.default_model}{default_marker}")
        else:
            print("    (none — run seed)")
        db.close()
    except Exception as e:
        print(f"    DB error: {e}")

    # Supported models
    print("\n  Supported Models:")
    from app.services.models import SUPPORTED_MODELS
    for m in SUPPORTED_MODELS:
        print(f"    {m.provider:12s} {m.model:50s} {m.label}")

    # Fallback chain
    from app.services.model_router import FALLBACK_CHAIN
    print(f"\n  Fallback Chain: {' → '.join(FALLBACK_CHAIN)}")

    print("\n  Endpoints:")
    print(f"    Backend:  http://localhost:9876")
    print(f"    Frontend: http://localhost:4567")
    print(f"    API Docs: http://localhost:9876/docs")

    print("\n" + "=" * 60)
    print()


@app.get("/health")
def health():
    return {"ok": True, "app": settings.app_name}
