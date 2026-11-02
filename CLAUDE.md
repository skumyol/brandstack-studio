# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

BrandStack Studio is an AI workspace for brand strategists. It has a FastAPI + LangGraph backend (`apps/api`) and a Next.js frontend (`apps/web`). The product is **workflow-first, chat-second**. Every AI response belongs to a project, a workflow step, an agent persona, and a provider/model, and can be saved as a versioned output document.

## Commands

The canonical local ports are **API 9876** and **web 4567**. The web app proxies `/api/*` to the backend (`apps/web/next.config.mjs`, `BACKEND_INTERNAL_URL`, default `http://127.0.0.1:9876`). Note that the `Makefile`'s `api`/`web` targets use port 8000 and `npm`. Those values are out of date, so use the commands below.

```bash
./run_dev.sh                 # uv sync, seed, start API :9876 and web :4567 (kills existing processes on those ports)
./run_dev.sh --check         # report which servers are up

# Backend (apps/api, Python ≥3.11, uv)
uv sync --extra dev
uv run python -m app.seed    # idempotent; demo login demo@brandstack.dev / password123
uv run uvicorn app.main:app --reload --port 9876
uv run pytest                                   # unit tests; `integration` marker excluded by default (addopts)
uv run pytest tests/test_api.py::TestAuth::test_login -q   # single test
uv run pytest -m integration -v                 # real LLM calls; needs NVIDIA/OPENROUTER/DEEPSEEK keys in .env

# Frontend (apps/web, pnpm)
pnpm install
pnpm dev                     # next dev --port 4567
pnpm build
pnpm exec tsc --noEmit       # typecheck (TypeScript 7 / native Go compiler; see docs/typescript-7.md)
pnpm test:e2e                                    # Playwright; starts/reuses `pnpm dev`
pnpm exec playwright test e2e/studio-team.spec.ts -g "removal"   # single spec / test

# Workflow knowledge generator (run from repo root)
python scripts/generate_workflow_knowledge.py           # regenerate derived prompts/skills
python scripts/generate_workflow_knowledge.py --check   # CI drift check
```

The repo has no ESLint, Prettier, or Ruff configuration.

`apps/web/AGENTS.md` (imported by `apps/web/CLAUDE.md`) says that this Next.js (16 canary) differs from the versions in your training data. Read the relevant guide in `apps/web/node_modules/next/dist/docs/` before writing Next.js code. `next dev` writes that block back into the file if it is removed.

## Architecture

### Backend request → LLM path

- `app/main.py` creates tables with `Base.metadata.create_all`. It then runs **hand-written, idempotent `ALTER TABLE` migrations inline at import time**, because there is no Alembic. Add a new column in two places: the model in `app/models.py`, and a guarded `ALTER TABLE` block in `main.py`. The `lifespan` hook initializes the LangGraph `AsyncSqliteSaver` checkpointer.
- Routers live in `app/routers/`. Access control is centralized in `app/deps.py`: `get_current_user` uses an httpOnly cookie, and `ensure_project_access(project_id, db, user, min_role=...)` and `ensure_org_member` enforce org roles (owner/admin/member/viewer). Every project-scoped endpoint must call `ensure_project_access` with the correct `min_role`, because viewers are read-only at the API boundary.
- Chat streaming (`routers/chat_stream.py`: `/stream`, `/brainstorm/stream`, `/multimodal/stream`, `/stream/resume`) runs the compiled graphs in `services/workflow_graph.py`. The nodes are in `services/graph_nodes.py` and the state is in `services/graph_state.py`. Nodes stream chunks through LangGraph's `get_stream_writer()` straight to SSE. Each node opens its own `SessionLocal`. Do not pass ORM objects across the stream boundary; pass IDs instead.
- Main graph: `retrieve_context → save_user_message → (hermes | chat) → intake_post | critique → regenerate?`. `chat_node` runs a tool-calling loop of up to 3 iterations (`services/tools.py`) before it streams. Validation (`output_validator.py`) and self-critique run after generation.
- `services/model_router.py` routes calls across providers (NVIDIA, OpenRouter, DeepSeek, OpenAI, Anthropic, Qwen), with retry/backoff and fallback. The `mock` provider is used when a user has no keys ("Preview mode"), and tests rely on it. `services/model_routing.py` resolves `provider/model="auto"` by workflow-step category.
- `services/context_retrieval.py` builds the prompt context under a token budget. The order is: brief → completed-step summaries → active-step outputs → chat history, with lower-priority sections truncated first.
- Hermes (`services/hermes_bridge.py`) is an optional subprocess or docker-exec agent sidecar. It is disabled by default (`HERMES_ENABLED`) and falls back to `chat_node`.
- `services/event_bus.py` + `GET /projects/{id}/outputs/events` provide SSE for real-time output and feedback refresh in the UI.
- Exports (`services/exports.py`, `deck.py`, `idml_export.py`, `indesign.py`) render Markdown, DOCX, PPTX, Deck JSON (`packages/schemas/brand-deck.schema.json`), InDesign `.idjs`, and IDML.

Config comes from `app/core/config.py` (pydantic-settings, reads `.env`). The default DB is SQLite in WAL mode (`brandstack.db`), and graph checkpoints go to `brandstack_checkpoints.db`.

### Generated prompt knowledge (don't hand-edit)

`STEP_INSTRUCTIONS` in `apps/api/app/services/prompts.py` and `packages/hermes-skills/brandstack/*.md` are **generated** from `../brandstack_back/commands/*.md`. That directory is a sibling of this repo, not part of it. Edit the command files and rerun the generator. CI (`.github/workflows/skill-drift-check.yml`) fails on drift. The `AGENTS` persona dict in `prompts.py` is hand-maintained. The master prompt is `packages/prompts/brandstack-master.md`.

### Frontend

- App Router pages: `app/projects/[projectId]` (studio workspace), `app/projects/[projectId]/present`, `app/client/[token]` (public client review, live presentation), and `app/settings`.
- `lib/api.ts` is the single API client: the `api<T>()` helper plus all shared response types. Auth is cookie-based (`credentials: "include"`). The `getToken`/`setToken` functions are no-op stubs.
- Workspace UI is in `components/workspace/`: three panes (process / thinking / saved outputs) that collapse into tabbed panels below 1280px. Client-facing UI is in `components/client/` and `components/presentation/`. `lib/presentation-ws.ts` handles live presentation sessions over WebSocket.
- Playwright specs in `e2e/` mostly stub the backend with `page.route('**/api/**', ...)` (see the `mockStudio` helper pattern), so they don't need the API running.

### Tests

Backend tests (`apps/api/tests/conftest.py`) use an in-memory SQLite `StaticPool` and inject `test_session_factory` into `graph_nodes` and the middleware. They also reset the checkpointer and graph singletons, the Hermes semaphore, and rate limiting before each test. Use the `client` and `auth_headers` fixtures. Integration tests in `tests/integration/` load keys from the root or `apps/api` `.env` and skip when none are present.

Importing `app.main` runs `create_all` and the inline migrations against `DATABASE_URL`, and the default is the dev `./brandstack.db`. Its `-wal`/`-shm` files are tracked in git, so a test run dirties them. Set `DATABASE_URL=sqlite:////tmp/x.db CHECKPOINTER_DB_PATH=/tmp/x_ckpt.db` when running tests outside the main dev checkout, and never commit those files.

Auto model routing follows `MODEL_ROUTING_POLICY` (`openrouter_first` by default, or `category`). Usage is billed inside `ModelRouter`: `complete()` and `complete_with_tools()` record usage themselves, so pass `usage={"project_id": ..., "agent": ..., "workflow_step": ...}` instead of calling `record_llm_usage` after them. After a stream, call `record_llm_usage` on the **same** router instance, so a fallback provider is billed correctly.

Deployment is manual; there is no CI deploy. `docs/release-checklist.md` lists the steps local tests can't prove: the paid-provider integration run, `scripts/verify_deployment.py` against the deployed URL, and the native InDesign check.

## Design and product docs

- `DESIGN.md` is the UI design system: palette, Georgia display and Arial functional type, 6px/8px radii, layout breakpoints, and interaction and recovery rules. The shared component classes (`studio-button`, `studio-card`, `input`, `label`, `display-title`) are in `apps/web/app/globals.css`, and the theme colors are in `tailwind.config.ts`. UI changes should be verified at 375px, 768px, and 1440px.
- `docs/architecture.md` is the detailed module and data-model reference.
- `docs/source-of-truth.md` covers the generator.
- `docs/hermes-*.md` covers the sidecar.
- `docs/platform-security.md` and `docs/secrets-rotation.md` cover `APP_SECRET`, `JWT_SECRET`, and `ENCRYPTION_KEY`.
