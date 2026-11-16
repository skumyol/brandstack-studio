from functools import lru_cache
import os
import sys
from pydantic_settings import BaseSettings
from pydantic import Field

_DEV_SECRET = "dev-only-insecure-secret-change-in-production"

class Settings(BaseSettings):
    app_name: str = "BrandStack Studio"
    app_env: str = "development"
    app_secret: str = _DEV_SECRET
    jwt_secret: str = ""  # if empty, falls back to app_secret
    encryption_key: str = ""  # if empty, falls back to app_secret
    database_url: str = "sqlite:///./brandstack.db"
    access_token_expire_minutes: int = 1440
    cors_origins: str = "http://localhost:4567"

    # Rate limiting
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 100  # writes (POST/PUT/PATCH/DELETE) per window
    rate_limit_read_requests: int = 600  # reads (GET/HEAD) per window; a workspace load is ~25
    rate_limit_window: int = 60  # seconds

    # Web research for the chat `web_search` tool. Checked in order: Tavily,
    # Brave, then the user's OpenRouter key (web plugin), then DuckDuckGo.
    tavily_api_key: str = ""
    brave_search_api_key: str = ""
    openrouter_search_model: str = "deepseek/deepseek-v4.1-flash"
    # Image understanding (moodboards, uploaded references). The default chat
    # model (deepseek-v4-pro) is text-only, so images go to a Qwen multimodal model.
    openrouter_vision_model: str = "qwen/qwen3.8-flash"

    # Background jobs (DB-backed queue; see app/services/jobs.py)
    jobs_worker_enabled: bool = True
    jobs_poll_sec: float = 1.0
    jobs_max_per_project_hour: int = 120

    # Feature flags for the project-intelligence rollout. Defaults keep the
    # existing studio; roles still have their own off/shadow/apply modes.
    feature_chat_first_workspace: bool = False
    feature_artifacts: bool = True
    feature_research: bool = True

    # File uploads
    upload_dir: str = "./uploads"
    upload_max_size: int = 10 * 1024 * 1024  # 10MB

    # LLM provider defaults
    openrouter_referer: str = "http://localhost:4567"
    anthropic_max_tokens: int = 4000
    auto_critique_timeout_sec: float = 30.0
    llm_request_timeout_sec: float = Field(default=240.0, gt=0)
    # Auto model routing: "openrouter_first" (default) or "category".
    # See app/services/model_routing.py.
    model_routing_policy: str = "openrouter_first"

    # Hermes Agent (Phase 17)
    hermes_enabled: bool = False
    hermes_bin: str = "hermes"
    hermes_home_root: str = ".hermes_homes"
    hermes_timeout_sec: int = 120
    hermes_streaming_mode: str = "chunked"  # "chunked" (Phase 1) | "line" (Phase 2) | "acp" (alias for "line")
    hermes_chunk_size: int = 200
    hermes_chunk_delay_ms: int = 10
    hermes_max_concurrent: int = 3
    hermes_docker_container: str = ""  # empty = direct mode, "hermes-sidecar" = docker exec mode
    hermes_skills_dir: str = "packages/hermes-skills"  # path to committed skill bundle
    hermes_self_improvement: bool = False  # OFF by default for v1
    checkpointer_db_path: str = "brandstack_checkpoints.db"  # LangGraph SqliteSaver DB

    class Config:
        env_file = ".env"
        extra = "ignore"

    @property
    def effective_jwt_secret(self) -> str:
        return self.jwt_secret or self.app_secret

    @property
    def effective_encryption_key(self) -> str:
        return self.encryption_key or self.app_secret

@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.app_env == "production":
        if settings.app_secret == _DEV_SECRET:
            print("FATAL: APP_SECRET must be set in production environment", file=sys.stderr)
            os._exit(1)
        if not settings.jwt_secret:
            print("WARNING: JWT_SECRET not set — falling back to APP_SECRET. Set JWT_SECRET for independent rotation.", file=sys.stderr)
        if not settings.encryption_key:
            print("WARNING: ENCRYPTION_KEY not set — falling back to APP_SECRET. Set ENCRYPTION_KEY for independent rotation.", file=sys.stderr)
    return settings
