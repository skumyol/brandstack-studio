"""
Integration test fixtures — real LLM API calls.

These tests require real provider API keys. They are loaded automatically
from the project .env file (root or apps/api). If no keys are found,
all integration tests are skipped.

Run with: make test-integration
Or:      cd apps/api && uv run pytest -m integration -v
"""
import os
import pathlib
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Load .env files if they exist (no manual export needed)
for _env_path in [
    pathlib.Path(__file__).resolve().parents[4] / ".env",       # repo root
    pathlib.Path(__file__).resolve().parents[2] / ".env",       # apps/api
]:
    if _env_path.exists():
        for _line in _env_path.read_text().splitlines():
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _, _v = _line.partition("=")
                os.environ.setdefault(_k.strip(), _v.strip())

from app.db.session import Base, get_db
from app.main import app
from app.core.security import hash_password, encrypt_secret, create_access_token
from app.models import User, ProviderKey, Project, ProjectBrief, WorkflowStep
from app.services.prompts import WORKFLOW_STEPS


# Collect available provider keys from env
_AVAILABLE_PROVIDERS = {}
for env_var, provider, model in [
    ("NVIDIA_API_KEY", "nvidia", "mistralai/mistral-medium-3.5-128b"),
    ("OPENROUTER_API_KEY", "openrouter", "meta-llama/llama-3.3-70b-instruct:free"),
    ("DEEPSEEK_API_KEY", "deepseek", "deepseek-chat"),
]:
    key = os.environ.get(env_var, "")
    if key:
        _AVAILABLE_PROVIDERS[provider] = (key, model)


# Skip all integration tests if no API keys
pytestmark = [
    pytest.mark.skipif(
        not _AVAILABLE_PROVIDERS,
        reason="No LLM API keys found in env (set NVIDIA_API_KEY, OPENROUTER_API_KEY, or DEEPSEEK_API_KEY)",
    ),
    pytest.mark.timeout(300),
]


def get_first_available_provider():
    """Return (provider, model, api_key) for the first available provider."""
    for provider, (key, model) in _AVAILABLE_PROVIDERS.items():
        return provider, model, key
    return None, None, None


@pytest.fixture(scope="function")
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()

    # Wire graph nodes to use the same in-memory DB
    from app.services import graph_nodes
    graph_nodes.test_session_factory = Session

    yield session
    session.close()
    graph_nodes.test_session_factory = None
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def user_with_keys(db_session):
    """Create a user with real provider keys seeded from env."""
    user = User(
        email="integration@test.com",
        name="Integration Tester",
        password_hash=hash_password("testpassword123"),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    for provider, (api_key, model) in _AVAILABLE_PROVIDERS.items():
        db_session.add(ProviderKey(
            user_id=user.id,
            provider=provider,
            label=f"{provider} (integration test)",
            encrypted_api_key=encrypt_secret(api_key),
            default_model=model,
            is_default=(provider == "nvidia"),
        ))
    db_session.commit()

    token = create_access_token(str(user.id))
    return user, token


@pytest.fixture
def auth_headers(user_with_keys):
    _, token = user_with_keys
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def project_with_brief(db_session, user_with_keys):
    user, _ = user_with_keys
    project = Project(
        owner_id=user.id,
        name="Integration Test Hotel",
        project_type="hotel",
        market="Shanghai",
        client_name="Test Client",
        operator_name="Independent",
        stage="strategy",
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    db_session.add(ProjectBrief(
        project_id=project.id,
        content_markdown="# Test Hotel Brief\n\nA 100-key luxury hotel in Shanghai.",
    ))
    for idx, (key, label) in enumerate(WORKFLOW_STEPS):
        status = "completed" if idx == 0 else "active" if idx == 1 else "blocked"
        db_session.add(WorkflowStep(
            project_id=project.id,
            step_key=key, label=label,
            order_index=idx, status=status,
        ))
    db_session.commit()
    return project
