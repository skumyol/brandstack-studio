# Platform & Security

## Rate Limiting (`app/middleware.py`)

In-memory sliding window rate limiter per user + IP.

### Configuration

- `rate_limit_enabled`: True/False (default: True)
- `rate_limit_requests`: 100 (default)
- `rate_limit_window`: 60 seconds (default)

### How It Works

- `RateLimitMiddleware` tracks request counts per user (authenticated) or IP (unauthenticated) in a sliding window
- Uses in-memory `defaultdict(deque)` with threading lock
- Returns `429 Too Many Requests` when limit exceeded
- Skipped for `/health`, `/docs`, `/openapi.json`, `/redoc` paths

## Audit Logging (`app/middleware.py`)

Middleware-based audit logging of all write operations.

### How It Works

- `AuditMiddleware` logs all `POST`, `PUT`, `PATCH`, `DELETE` requests
- Extracts resource type and ID from the URL path
- Records user ID (from JWT), action, resource type/ID, IP address, status code
- Stores in `AuditLog` table with timestamp

### Query

- `GET /audit` — Paginated query with filters (user_id, action, resource_type, date range)
- Results ordered by `created_at` descending

## Usage Tracking (`app/services/usage.py`)

Records LLM token usage and cost estimates per API call.

### How It Works

- `ModelRouter.record_llm_usage()` called after each LLM completion
- Input tokens estimated via `tiktoken` (cl100k_base) with char-estimate fallback
- Output tokens estimated the same way
- Cost calculated from `COST_PER_MILLION_TOKENS` table per provider/model
- Stored in `UsageRecord` table

### Cost Estimates

Costs are rough estimates based on provider pricing (in micro-cents):
- OpenAI GPT-4.1: $2/M input, $8/M output
- Anthropic Claude Sonnet: $3/M input, $15/M output
- DeepSeek Chat: $0.14/M input, $0.28/M output
- NVIDIA Mistral Medium: $0.30/M input, $0.60/M output
- OpenRouter Llama 3.3 70B: Free ($0)
- Mock: $0

### Query

- `GET /usage` — Aggregated usage stats with optional date range and project filter
- Returns total input/output tokens, cost estimate, and per-provider breakdown

## Secrets Management

### Encryption

- Provider API keys encrypted at rest using Fernet symmetric encryption (`cryptography` library)
- Encryption key derived from `ENCRYPTION_KEY` env var (falls back to `APP_SECRET`)

### Secrets Rotation

See `docs/secrets-rotation.md` for rotation procedures for:
- `APP_SECRET` — General application secret
- `JWT_SECRET` — JWT signing key
- `ENCRYPTION_KEY` — Provider key encryption key

### Production Guards

- Server refuses to start with default `_DEV_SECRET` in production environment
- Warns if `JWT_SECRET` or `ENCRYPTION_KEY` not set independently (falling back to `APP_SECRET`)

## Authentication

- httpOnly secure cookies (no localStorage tokens)
- JWT-based with configurable expiry (default: 1440 minutes / 24 hours)
- bcrypt password hashing via `passlib`
