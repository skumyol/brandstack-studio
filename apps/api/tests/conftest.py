import asyncio
import pytest
from collections import defaultdict, deque
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base, get_db
from app.main import app
from app.core.security import hash_password
from app.models import User
import app.middleware as middleware_module


@pytest.fixture(scope="function", autouse=True)
def disable_rate_limiting():
    """Disable rate limiting in tests by default."""
    middleware_module.RateLimitMiddleware._disabled = True
    middleware_module.RateLimitMiddleware._windows = defaultdict(deque)
    yield
    middleware_module.RateLimitMiddleware._disabled = False
    middleware_module.RateLimitMiddleware._windows = defaultdict(deque)


@pytest.fixture(scope="function", autouse=True)
def restore_job_handlers():
    """Tests register stub job handlers; never let them leak into other tests."""
    import app.services.memory_curator, app.services.source_pipeline, app.services.research, app.services.artifacts, app.services.critic  # noqa: F401
    from app.services import jobs
    saved = dict(jobs.HANDLERS)
    yield
    jobs.HANDLERS.clear()
    jobs.HANDLERS.update(saved)


@pytest.fixture(scope="function", autouse=True)
def reset_hermes_semaphore():
    """Reset the module-level Hermes semaphore between tests."""
    from app.services.hermes_bridge import reset_semaphore
    reset_semaphore()
    yield
    reset_semaphore()


@pytest.fixture(scope="function", autouse=True)
def reset_checkpointer():
    """Reset the module-level _checkpointer singleton and rebuild graphs between tests.

    Ensures clean state per test (no stale checkpoint data leaking between tests).
    """
    import app.services.workflow_graph as wg
    # Close existing async connection if any
    if wg._conn is not None:
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(wg._conn.close())
            else:
                loop.run_until_complete(wg._conn.close())
        except Exception:
            pass
    wg._checkpointer = None
    wg._conn = None
    # Reset lazy graph singletons so they rebuild with fresh checkpointer
    wg._workflow_graph = None
    wg._brainstorm_graph = None
    wg._multimodal_graph = None
    yield
    # Teardown: close connection and reset
    if wg._conn is not None:
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(wg._conn.close())
            else:
                loop.run_until_complete(wg._conn.close())
        except Exception:
            pass
    wg._checkpointer = None
    wg._conn = None
    wg._workflow_graph = None
    wg._brainstorm_graph = None
    wg._multimodal_graph = None
    # Clean up any leaked test session factory
    from app.services import graph_nodes
    graph_nodes.test_session_factory = None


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
    from app.services import jobs as jobs_module
    jobs_module.SessionFactory = lambda: session
    yield session
    jobs_module.SessionFactory = None
    session.close()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    # Wire up middleware to use the same test session
    def test_session_factory():
        return db_session

    middleware_module.test_session_factory = test_session_factory
    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()
    middleware_module.test_session_factory = None


@pytest.fixture
def auth_token(db_session):
    user = User(email="test@brandstack.dev", name="Test User", password_hash=hash_password("testpassword123"))
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    from app.core.security import create_access_token
    return create_access_token(str(user.id)), user.id


@pytest.fixture
def auth_headers(auth_token):
    token, _ = auth_token
    return {"Authorization": f"Bearer {token}"}


def pytest_collection_modifyitems(items):
    """Apply per-test timeouts: 30s for unit tests, 300s for integration tests."""
    for item in items:
        is_integration = any(m.name == "integration" for m in item.iter_markers(name="integration"))
        timeout_sec = 300 if is_integration else 30
        if item.get_closest_marker("timeout") is None:  # an explicit per-test timeout (e.g. the live pilot) wins
            item.add_marker(pytest.mark.timeout(timeout_sec))
