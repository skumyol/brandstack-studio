# Architecture

```text
Next.js Frontend
  → FastAPI Backend
    → Auth / Projects / Chat / Outputs / Exports
    → LangGraph Workflow Graph
      → Context Retrieval (RAG + semantic search)
      → Prompt Builder (agent personas, step instructions, master prompt)
      → Model Router (multi-provider fallback)
      → Provider Clients (NVIDIA, OpenRouter, DeepSeek, OpenAI, Anthropic, Qwen)
      → Tool Calling (web search, vision, file read, cross-project search)
      → Self-Critique Loop (critique → regenerate if weak)
      → Output Validation (per-step format checking)
      → Hermes Bridge (generalist agent sidecar)
    → Saved Output Documents (versioned, embeddings, approvals)
    → Export Renderers (PDF, Markdown, DOCX, PPTX, Deck JSON, IDJS, IDML)
    → Platform Services (audit, rate limiting, usage tracking)
```

## Core Principle

Workflow-first, chat-second.

## AI Architecture

### Model Router (`app/services/model_router.py`)

Multi-provider LLM router with rotating fallback chain.

- **Fallback chain**: NVIDIA → OpenRouter → DeepSeek (configurable)
- **Retry logic**: `MAX_RETRIES=5`, `MAX_429_RETRIES=2`, exponential backoff (`INITIAL_BACKOFF=1.0`)
- **Provider support**: OpenAI-compatible APIs (NVIDIA, OpenRouter, DeepSeek, Qwen) + native Anthropic streaming
- **Streaming**: SSE via `httpx.AsyncClient` with 120s read timeout
- **Error handling**: `RateLimitError` (429) and `ProviderError` (exhausted retries) trigger fallback to next provider
- **Default provider**: NVIDIA (avoids OpenRouter free-tier rate limits)
- **Default model**: `mistralai/mistral-medium-3.5-128b` (NVIDIA)

### Context Retrieval (`app/services/context_retrieval.py`)

Tiered project context assembly with token budget.

- **Priority order**: brief → step summaries (completed steps) → active step outputs → chat history → brainstorm → decisions → feedback → sources
- **Token budget**: 24,000 tokens (configurable). Low-priority sections truncated first; brief + outputs always kept.
- **Step summaries**: Completed steps use AI-generated summaries (compact) instead of full outputs. Active step gets full output documents.
- **Chat history**: Smart selection via `select_chat_history()` — recency-weighted relevance scoring (keyword overlap, step-match bonus, recency decay, length normalization) with greedy token-budget selection (6,000 tokens, 4 always-kept recent). No longer naive last-N messages.
- **Token counting**: Uses `tiktoken` (cl100k_base) with char-estimate fallback.
- **Cross-project search**: Semantic search first (embedding-based cosine similarity via `embedding_service.py`), falls back to ILIKE keyword matching. Embeddings auto-generated on output create/update.

### LangGraph Workflow Graph (`app/services/workflow_graph.py`)

Hybrid LangGraph integration — FastAPI handles HTTP/SSE, LangGraph orchestrates workflow state.

**Current graph (Phase 1 + self-critique + Hermes + brainstorm/multimodal):**

```text
Main chat graph:
  START → retrieve_context → save_user_message
    → should_route_to_hermes?
      ├── hermes → _route_after_chat → intake_post | critique | END
      └── chat   → _route_after_chat → intake_post | critique | END
    critique → should_regenerate? → regenerate → END | END
    intake_post → END

Brainstorm graph:
  START → retrieve_context → save_user_message → brainstorm → END

Multimodal graph:
  START → retrieve_context → save_user_message → multimodal → END
```

- **Nodes**: `retrieve_context_node`, `save_user_message_node`, `chat_node`, `hermes_node`, `intake_post_node`, `critique_node`, `regenerate_node`, `brainstorm_node`, `multimodal_node`
- **Streaming**: `get_stream_writer()` emits chunks directly to SSE layer (no LangChain model wrapper needed)
- **State**: `GraphState` TypedDict with project context, messages, workflow metadata, critique scores, regenerated flag
- **DB sessions**: Each node opens its own `SessionLocal` (no shared sessions)
- **Compilation**: Graph compiled once at module load
- **Tool calling**: `chat_node` runs a tool-calling loop (max 3 iterations) via `ModelRouter.complete_with_tools()` before streaming final response. Tools: web_search, cross_project_search, file_read, vision_analyze.
- **Self-critique**: Content-generating steps route to `critique_node` after chat. If any score is 'weak', `regenerate_node` re-runs with critique feedback.
- **Output validation**: `output_validator.py` checks Markdown structure, banned words, min length, per-step rules. Emits `validation` SSE event.
- **Hermes**: When `agent == "hermes"` and `hermes_enabled`, routes to `hermes_node` which calls `HermesBridge` subprocess. Falls back to `chat_node` on error.

**Checkpointer:** `AsyncSqliteSaver` persists graph state per `thread_id` to SQLite (`checkpointer_db_path`), enabling session state and streaming resume (`/stream/resume` endpoint) across server restarts. Falls back to `MemorySaver` (in-process) when `init_checkpointer()` hasn't been called (e.g., tests). Initialized in FastAPI `lifespan` startup.

### Tool Calling (`app/services/tools.py`)

AI can call tools mid-conversation for OpenAI-compatible providers (OpenAI, OpenRouter, DeepSeek, Qwen).

- **Tools**: `web_search` (DuckDuckGo HTML), `cross_project_search` (existing ILIKE search), `file_read` (output/source by ID), `vision_analyze` (model vision capability)
- **Flow**: `chat_node` does non-streaming `complete_with_tools()` → if tool_calls returned, executes them → appends results → re-calls (max 3 iterations) → streams final response
- **SSE events**: `tool_call` (tool name + args) and `tool_result` (tool name + truncated result) emitted to frontend
- **Frontend**: ChatPanel displays tool call indicators with status (running/done) and args
- **Non-tool providers**: Anthropic and mock skip tool calling, stream normally

### Hermes Bridge (`app/services/hermes_bridge.py`)

Subprocess wrapper for the Hermes generalist agent runtime.

- **Execution modes**: Direct (`hermes -z`) or Docker (`docker exec hermes-sidecar hermes -z`)
- **Per-project isolation**: `HERMES_HOME` at `<root>/<user_id>/<project_id>/`
- **Concurrency**: `asyncio.Semaphore` (`hermes_max_concurrent`)
- **Timeout**: `HermesTimeoutError` on `asyncio.wait_for` exceeding `hermes_timeout_sec`
- **Streaming modes**: Chunked (default — `hermes -z` runs to completion, output chunked into `HERMES_CHUNK_SIZE` pieces) or ACP (real-time line-by-line stdout reading via `asyncio.subprocess.PIPE`). Controlled by `HERMES_STREAMING_MODE` config.
- **Provider keys**: Decrypts user's `ProviderKey` records and passes as env vars to subprocess
- **Skills**: Safe toolset subset (`skills, web, memory, session_search, file, vision, todo, clarify`); risky toolsets disabled (`terminal, browser, code_execution, computer_use`). `image_gen` provider-gated via `supports_image_gen` flag.
- **Self-improvement**: OFF by default. When enabled, skill mutations logged via `SkillMutationLog` model.
- **Fallback**: `hermes_node` falls back to `chat_node` on `HermesDisabledError` or `HermesError`
- **Status endpoint**: `GET /hermes/status` returns enabled, mode, streaming_mode

### Prompt System (`app/services/prompts.py`)

- **Master prompt**: Loaded from `packages/prompts/brandstack-master.md` with fallback to hardcoded `AGENCY_STYLE`
- **Agent personas**: 10 roles (brand_strategist, hospitality_specialist, naming_director, verbal_identity_writer, experience_designer, client_partner, project_manager, red_team_critic, layout_engineer, hermes)
- **Critique modes**: Red Team (adversarial, strategic) and Internal (feasibility, client readiness, brief alignment)
- **Workflow steps**: 16 steps with per-step instructions. Project type-specific templates for hotel, retail, place.
- **Brief templates**: Structured field-based briefs per project type with auto-extraction from chat
- **Step summaries**: AI-generated summaries of completed workflow steps, saved as output documents
- **Task-aware temperature**: `STEP_TEMPERATURES` map varies temperature by workflow step type
- **Task-aware model routing**: `model_routing.py` resolves provider+model by step category (extraction/structured/strategy/critique/creative) when `auto` is selected
- **Source of truth**: `STEP_INSTRUCTIONS`, chat playbooks and Hermes skills are generated from this repository's `packages/workflow-commands/*.md` via `scripts/generate_workflow_knowledge.py`. CI rejects drift and missing command/skill files.

### Intent Classification (`app/services/intent_classifier.py`)

Auto-routes user messages to the best agent + workflow step.

- **Keyword matching**: Fast first pass — ordered keyword list maps to (agent, workflow_step) pairs. Bilingual (EN + CN keywords).
- **LLM fallback**: When keyword matching is ambiguous, an LLM call classifies the message into an agent + step.
- **Endpoint**: `POST /intent/classify`
- **Frontend**: "Auto (Intent)" agent option in ChatPanel — classifies before sending, shows "Classifying..." indicator.

### Output Validation (`app/services/output_validator.py`)

Checks AI-generated content against expected format per workflow step.

- **Banned words**: Generic luxury cliches ("sanctuary", "oasis", "hidden gem", etc.) flagged.
- **Per-step rules**: Naming >= 2 options, positioning >= 2 routes, deck_outline JSON schema, client_email greeting/signoff, critique 8 dimensions.
- **Structure checks**: Markdown heading presence, minimum length, required sections.
- **SSE event**: `validation` event emitted to frontend with `ValidationResult` (errors, warnings, missing_sections).
- **Integration**: Runs in `chat_node` and `multimodal_node` after response generation.

### Model Routing (`app/services/model_routing.py`)

Task-aware auto-selection of provider and model based on workflow step.

- **Step categories**: `extraction` (intake, client_review), `structured` (deck_outline, client_email), `strategy` (positioning, naming, brand_story), `critique` (critique), `creative` (brainstorm).
- **Model tiers**: Each provider has `strong` and `economy` models.
- **Routing policy** (`MODEL_ROUTING_POLICY`): `openrouter_first` (default) sends every Auto request to OpenRouter when that key exists, then falls back in category order. `category` uses the per-category best-first lists (e.g., strategy: OpenAI, Anthropic, NVIDIA, Qwen, DeepSeek, OpenRouter).
- **Resolution**: When `provider="auto"` or `model="auto"`, `resolve_model()` picks the best available provider+model for the step category.
- **Hermes bypass**: When `agent="hermes"`, returns `("hermes", "hermes-general")` — Hermes manages its own provider.

## Key Backend Modules

- auth
- provider keys
- projects (with org-based access control)
- workflow (step management, auto-summarization)
- chat (streaming via LangGraph, brainstorm, multimodal, tool calling)
- outputs (versioning, CRUD, approval workflow)
- critiques (red team + internal modes)
- exports (PDF, Markdown, DOCX, Deck JSON, InDesign `.idjs`, IDML, PPTX)
- InDesign panel copy-back (project editor access, source-output scope checks, persisted request IDs, separate unapproved drafts)
- organizations (CRUD, team management, roles)
- client access (token-based external sharing, feedback)
- style profiles (per-org visual style overrides)
- project templates (reusable workflow + brief templates)
- usage tracking (token counting + cost estimation per provider/model)
- audit logs (middleware-based, paginated query)
- rate limiting (in-memory sliding window per user+IP)
- hermes (generalist agent bridge, status endpoint)
- embeddings (semantic search via cosine similarity)

## Key Frontend Modules

- login/register
- project dashboard (with org selector, analytics stats, progress bars, filters)
- workspace
- workflow sidebar
- brief editor
- chat panel (with multimodal attachments, tool call indicators, guided onboarding, Hermes agent option)
- brainstorm panel
- model selector (Auto step-aware option)
- output library (with approval workflow, critique modes, inline editing)
- deck preview (visual slide editor with inline editing, drag-reorder, bullet management)
- client workspace (public `/client/[token]` view)
- settings

## Data Models

```text
User
  ├── ProviderKey (per-user API keys, encrypted)
  ├── OrgMember → Organization
  │     ├── StyleProfile (per-org visual style: font, accent, grid, margin)
  │     └── ProjectTemplate (reusable workflow + brief templates)
  └── Project
        ├── ProjectBrief (markdown + structured JSON fields)
        │     └── BriefVersion (version history with restore)
        ├── WorkflowStep (16 steps, status-tracked)
        ├── ChatThread → ChatMessage (per-step, per-thread, per-agent)
        ├── OutputDocument (versioned, typed by workflow step)
        │     ├── OutputVersion
        │     ├── OutputEmbedding (vector for semantic search)
        │     ├── Critique (red team or internal mode)
        │     └── ApprovalRecord (submit/approve/reject with comments)
        ├── ClientAccess (token-based external sharing)
        ├── DecisionLog
        ├── FeedbackItem
        ├── SourceMaterial (with file_path, mime_type, file_size)
        │     └── DocumentChunk (chunked text with content_hash + embedding)
        ├── ExportJob
        ├── AuditLog (per-user action logging)
        └── UsageRecord (token + cost tracking per LLM call)

SkillMutationLog (Hermes skill change audit trail)
PromptTemplate (user-managed prompt overrides with versioning)
```

## Tech Stack

```text
Frontend: Next.js + Tailwind + shadcn/ui
Backend: FastAPI + LangGraph
Database: SQLite (WAL mode)
AI: Model router across NVIDIA / OpenRouter / DeepSeek / OpenAI / Anthropic / Qwen
Generalist Agent: Hermes runtime (containerized sidecar, Phase 17)
Package Manager: pnpm (frontend), uv (backend)
```

## Known Gaps

All previously tracked gaps have been resolved. See `README.md` → "Known Gaps" for the full checklist.

### Previously tracked (all resolved)

- ~~**Keyword-based search only**~~ → Semantic search via `embedding_service.py` (cosine similarity) is primary; ILIKE is fallback.
- ~~**No incremental indexing**~~ → `DocumentChunk` with `content_hash` skip. Re-indexing only when content changes.
- ~~**No server-side session state**~~ → `MemorySaver` checkpointer persists graph state per `thread_id` in-process.
- ~~**No streaming resume**~~ → `GET /projects/{id}/chat/stream/resume` retrieves checkpoint state and resumes.
- ~~**No file storage**~~ → `SourceMaterial` has `file_path`, `mime_type`, `file_size`. Files persisted to `uploads/{project_id}/`.
- ~~**No document chunking**~~ → `DocumentChunk` model with 1000-char overlapping chunks (200 overlap).
- ~~**No brief version history**~~ → `BriefVersion` model with list + restore endpoints.
- ~~**No thread auto-title**~~ → First user message becomes thread title (truncated to 60 chars).
- ~~**Retry on failed stream**~~ → Retry button shown on error, re-sends last failed message.
- ~~**Message pagination**~~ → Messages loaded in pages of 50 with "Load earlier messages" button.
- ~~**Optimistic UI rollback**~~ → Failed `send()` removes orphan user message from UI.

### Current limitations (not bugs, by design)

- **Checkpointer uses SQLite in production** — `AsyncSqliteSaver` persists state to `checkpointer_db_path`. Falls back to `MemorySaver` (in-process, lost on restart) when async init hasn't run (tests, dev without lifespan).
- ~~**No collaborative editing**~~ → SSE event bus (`event_bus.py`) + `GET /projects/{id}/outputs/events` endpoint. Frontend subscribes via `EventSource`, auto-reloads on output changes.
- **Embeddings require an API key** — Semantic search falls back to ILIKE when no embedding provider key is available.
- **Hermes is disabled by default** — Requires sidecar container and explicit `HERMES_ENABLED=true` config.
