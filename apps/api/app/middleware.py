"""Middleware for audit logging and rate limiting."""
import time
import logging
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.session import SessionLocal
from app.models import AuditLog

log = logging.getLogger("brandstack")

# Override hook for tests — set this to a test session factory
test_session_factory = None

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
SKIP_PATHS = {"/health", "/docs", "/openapi.json", "/redoc", "/favicon.ico"}


def _get_session():
    if test_session_factory is not None:
        return test_session_factory()
    return SessionLocal()


def _extract_resource(path: str) -> tuple[str, int | None]:
    """Extract resource_type and resource_id from a REST path.

    Examples:
        /projects/5/brief  -> ("projects", 5)
        /projects          -> ("projects", None)
        /outputs/3/status  -> ("outputs", 3)
        /auth/login        -> ("auth", None)
    """
    parts = [p for p in path.strip("/").split("/") if p]
    if not parts:
        return ("", None)
    resource_type = parts[0]
    resource_id = None
    for part in parts[1:]:
        try:
            resource_id = int(part)
            break
        except ValueError:
            continue
    return (resource_type, resource_id)


class AuditMiddleware(BaseHTTPMiddleware):
    """Logs write operations (POST/PUT/PATCH/DELETE) to the audit_logs table."""

    async def dispatch(self, request: Request, call_next):
        if request.method not in WRITE_METHODS or request.url.path in SKIP_PATHS:
            return await call_next(request)

        # Extract user_id from token (without requiring auth — just for logging)
        user_id = None
        cookie_token = request.cookies.get("brandstack_token")
        auth_header = request.headers.get("authorization", "")
        raw_token = cookie_token or (auth_header.replace("Bearer ", "") if auth_header.startswith("Bearer ") else "")
        if raw_token:
            subject = decode_access_token(raw_token)
            if subject:
                try:
                    user_id = int(subject)
                except (ValueError, TypeError):
                    pass

        response = await call_next(request)

        # Only log successful and client-error responses (skip 5xx to avoid noise)
        if response.status_code < 500:
            resource_type, resource_id = _extract_resource(request.url.path)
            action = f"{request.method} {request.url.path}"

            db = None
            try:
                db = _get_session()
                db.add(AuditLog(
                    user_id=user_id,
                    action=action,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    details_json="{}",
                    ip_address=request.client.host if request.client else "",
                    status_code=response.status_code,
                ))
                db.commit()
            except Exception as e:
                log.warning(f"Audit log write failed: {e}")
                if db:
                    try:
                        db.rollback()
                    except Exception:
                        pass
            finally:
                if db:
                    try:
                        db.close()
                    except Exception:
                        pass

        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """In-memory sliding window rate limiter per user+IP."""

    # Class-level so tests can reset easily
    _windows: dict = defaultdict(deque)
    _lock = Lock()
    _disabled = False  # Tests set this to True

    async def dispatch(self, request: Request, call_next):
        if self._disabled:
            return await call_next(request)
        settings = get_settings()
        if not settings.rate_limit_enabled or request.url.path in SKIP_PATHS:
            return await call_next(request)

        # Identify client: user_id if authenticated, else IP
        client_key = request.client.host if request.client else "unknown"
        cookie_token = request.cookies.get("brandstack_token")
        auth_header = request.headers.get("authorization", "")
        raw_token = cookie_token or (auth_header.replace("Bearer ", "") if auth_header.startswith("Bearer ") else "")
        if raw_token:
            subject = decode_access_token(raw_token)
            if subject:
                try:
                    client_key = f"user:{int(subject)}"
                except (ValueError, TypeError):
                    pass

        now = time.time()
        window = settings.rate_limit_window
        # Reads and writes get separate budgets: a single workspace load issues
        # ~25 GETs, so one shared budget throttled normal navigation.
        is_read = request.method in ("GET", "HEAD", "OPTIONS")
        max_requests = settings.rate_limit_read_requests if is_read else settings.rate_limit_requests
        bucket = f"{client_key}:{'read' if is_read else 'write'}"

        with self._lock:
            dq = self._windows[bucket]
            # Evict expired entries
            while dq and dq[0] < now - window:
                dq.popleft()
            if len(dq) >= max_requests:
                retry_after = int(window - (now - dq[0])) + 1
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded", "retry_after": retry_after},
                    headers={"Retry-After": str(retry_after)},
                )
            dq.append(now)

        return await call_next(request)
