from functools import lru_cache
import os
import sys
from pydantic_settings import BaseSettings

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
    rate_limit_requests: int = 100
    rate_limit_window: int = 60  # seconds

    # File uploads
    upload_dir: str = "./uploads"
    upload_max_size: int = 10 * 1024 * 1024  # 10MB

    # LLM provider defaults
    openrouter_referer: str = "http://localhost:4567"
    anthropic_max_tokens: int = 4000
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
