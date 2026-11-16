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
- **Tool calling**: streaming and non-streaming chat share `gather_tool_evidence()` for role-scoped, tool-only planning before final generation. The loop has three total calls, three planning rounds and a 90-second budget; observations support dependent reads. Tools: search_project, file_read, cross_project_search, web_search, vision_analyze, request_research. See `docs/ai-features.md` for assignment and enforcement.
- **Self-critique**: Content-generating steps route to `critique_node` after chat. If any score is 'weak', `regenerate_node` re-runs with critique feedback.
- **Output validation**: `output_validator.py` checks Markdown structure, banned words, min length, per-step rules. Emits `validation` SSE event.
- **Hermes**: When `agent == "hermes"` and `hermes_enabled`, routes to `hermes_node` which calls `HermesBridge` subprocess. Falls back to `chat_node` on error.

**Checkpointer:** `AsyncSqliteSaver` persists graph state per `thread_id` to SQLite (`checkpointer_db_path`), enabling session state and streaming resume (`/stream/resume` endpoint) across server restarts. Falls back to `MemorySaver` (in-process) when `init_checkpointer()` hasn't been called (e.g., tests). Initialized in FastAPI `lifespan` startup.

### Tool Calling (`app/services/tools.py`)

AI can call tools mid-conversation for OpenAI-compatible providers (OpenAI, OpenRouter, DeepSeek, Qwen).

- **Tools**: `web_search` (DuckDuckGo HTML), `cross_project_search` (existing ILIKE search), `file_read` (output/source by ID), `vision_analyze` (model vision capability), `search_project` (hybrid retrieval over the project's knowledge, sources, conversation and outputs), `request_research` (proposes cited research; waits for user approval)
- **Flow**: `gather_tool_evidence()` performs non-streaming tool-only planning → validates and executes role/task-allowed calls → folds untrusted observations into the user turn → plans dependent calls if needed → final generation streams separately. No keyword gate; no tools run when the planner finds supplied context sufficient.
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

## Project Intelligence

BrandStack is organised around **one Lead Strategist** (the only agent the user talks to) backed by a persistent **project intelligence layer** and **event-driven specialist workers**. The user experiences one strategic conversation; the system keeps the project's knowledge coherent in the background.

```text
USER  ── conversation · files · feedback · decisions
  │
LEAD STRATEGIST (conversation_agent role; Kimi or any admin-chosen model)
  │  reads context_block() + retrieval, delegates typed tasks, drafts artifacts
PROJECT INTELLIGENCE LAYER
  knowledge_records · project_revisions · search_chunks · artifacts · research_notes
  │
DURABLE JOBS (jobs table → worker) ── memory.curate · source.process · research.run
                                       critique.run · artifact.generate · embeddings.reindex
```

### Knowledge (`services/knowledge.py`)

- `KnowledgeRecord`: `subject`, `content`, `category` (fact | constraint | hypothesis | proposal | decision | preference), `source_type`/`source_ref` (message id, document + page, research note), `status` (proposed | accepted | rejected | superseded), `authority` (inferred < source_supported < user_stated < user_confirmed), `supersedes_id`, `conflicts_with_id`, `reason`.
- Records are never deleted. A revised value supersedes the old one; `history()` returns the chain. Single-valued categories (fact, decision) keep one live value per subject.
- `commit_patch(ops, base_revision, actor)` validates and commits atomically. Ops: `add`, `revise`, `accept`, `reject`. A stale `base_revision` raises `StaleRevision` (HTTP 409).
- Authority policy (in code): only the user can set `user_confirmed` or accept/reject proposals; an agent change that conflicts with a confirmed or stronger record is stored as a **proposal** linked to the record it conflicts with and surfaced in chat/Items to review.
- The brief is a **view** that never destroys hand-written text: `sync_brief` regenerates brief *fields* from accepted knowledge (snapshotting a `BriefVersion`, `source="knowledge"`). A brief that is empty or purely the rendering of its fields is regenerated; a brief containing prose keeps that prose byte for byte and gets the generated rendering only inside a `<!-- knowledge:start/end -->` block that later syncs replace in place. `backfill_from_brief` imports legacy briefs. Legacy intake auto-extract also backfills into knowledge.
- Accepted knowledge changes flag dependent artifacts as potentially outdated (`artifacts.mark_affected`).

### Lead Strategist

- `retrieve_project_context` adds a `knowledge` section (confirmed decisions/constraints first, then facts/preferences, then an OPEN list of unconfirmed proposals and conflicts) with guidance on treating confirmed vs provisional items. It is protected from token-budget truncation.
- `agent_roles.conversation_override` applies the admin-selected model when the request left provider/model on `auto`; an explicit picker choice always wins.
- Tools added to the chat loop: `search_project` (hybrid retrieval over the project, with page numbers) and `request_research` (creates a research task that **waits for user approval**).

### Agent roles and model configuration (`services/agent_roles.py`)

Per-user rows in `agent_role_settings` (admin panel → Settings → AI team) choose provider, model, enabled and mode for: `conversation_agent`, `memory_curator`, `source_analyst`, `research_analyst`, `strategy_critic`, `embedding`. A role with no usable provider key falls back to Preview (mock) mode. Modes for workers that change state: `off`, `shadow` (record only; `GET /projects/{id}/knowledge-shadow` compares would-be writes with live knowledge), `apply`. The curator defaults to `shadow`.

### Durable jobs and events (`services/jobs.py`)

The `jobs` table is the queue (Postgres later: `FOR UPDATE SKIP LOCKED`/pgmq). Guarantees: idempotent enqueue by key, retry with exponential backoff then `dead`, per-job timeout, cancel/supersede, one running job per project, stale-lock reclaim, per-project hourly budget (`JOBS_MAX_PER_PROJECT_HOUR`), `StaleRevision` retried immediately. Completion writes the result, then a `project_events` row, then notifies SSE subscribers. Clients recover missed events with `GET /projects/{id}/agent-events?after=<id>`. Job APIs: list, cancel, retry, approve/reject (for `awaiting_approval` tasks).

### Specialist workers

- **Memory Curator** (`memory_curator.py`, job `memory.curate`, enqueued from `save_user_message_node` for material messages): extracts durable knowledge and corrections. The model supplies a verbatim `quote`; only quotes found in the user's message earn `user_stated`/accepted. Everything else is an inferred proposal.
- **Source Analyst** (`source_pipeline.py`, jobs `source.process`/`source.reprocess`): upload → per-page native text, or vision/OCR for scanned/image pages (`source_pages` tracks each page so only failures are retried) → fragments (`text`, `ocr`, `visual` kept separate, with page refs) → embeddings → knowledge proposals that must quote the page verbatim and are rejected if instruction-like. Document text is untrusted data.
- **Research Analyst** (`research.py`, job `research.run`): decompose → search (Tavily/Brave/OpenRouter web/DuckDuckGo) → dedupe/classify evidence → synthesise with source ids → validate. Findings without a valid citation move to `unsupported`; contradictions need ≥2 sources; implications become proposed hypotheses only. Notes carry research dates and an "evidence, not a conclusion" status.
- **Strategy Critic** (`critic.py`, job `critique.run`): rule checks (no basis, stale inputs, echo of rejected directions, violating a confirmed "avoid…" constraint) plus an LLM critique; verdict derives from issues. The Lead then revises or defends each issue; accepted sections are never edited; hard constraint violations cannot be defended. Only unresolved or defended **high** issues reach the user.
- **Delegation** (`delegation.py`): typed `TaskSpec` (objective, scope, allowed tools, budget, snapshot revision, approval). Lead-initiated research needs approval; user-requested research does not.
- Workflow/milestone status is deterministic rules, not an LLM agent.

### Retrieval (`services/retrieval.py`, `services/embeddings.py`)

`search_chunks` unifies four collections: knowledge, source (documents and research), conversation, artifact. Search = reciprocal-rank fusion of vector similarity and BM25-style keyword scoring, multiplied by authority and recency, optionally reranked. Each chunk records `embed_model`, `embed_dim`, `index_version`; vectors with a different identity are never compared, and `reembed_stale`/`embeddings.reindex` migrates after a model change. Default embedding model: `qwen/qwen3-embedding-8b` via OpenRouter (offline hashing vectors in Preview mode). All retrieval is project-scoped. The legacy `DocumentChunk` path remains for existing features.

### Artifacts (`services/artifacts.py`)

Editable, versioned deliverables (`artifacts`, `artifact_versions`, `artifact_dependencies`, `artifact_critiques`): kinds include positioning, brand DNA, pillars, narrative, verbal identity, naming, guest journey, deck narrative. Lifecycle `exploring → drafting → internal_review → user_review → approved → superseded`. Competing directions share a `direction_group` and coexist. Edits are section-aware with optimistic versioning (HTTP 409 on a stale base); accepted sections are protected from AI edits. Approving records a `user_confirmed` decision plus rejected alternatives and reasons in knowledge. Replacing a decision or approved artifact flags dependents (`stale`) and emits `artifact.stale`; nothing is rewritten silently.

### Frontend

- `ChatFirstWorkspace`: chat is the main surface; a collapsible project panel (dialog on phones) with Overview, Confirmed decisions, Research & sources, Active work, Deliverables, Items to review. Drag-and-drop/paste uploads become project sources with live processing status (`UploadTray`). Agent activity is shown as plain-language notes via `useAgentEvents` (replay-safe polling).
- Rollout: classic studio stays the default. Chat-first is chosen by `?view=chat|classic`, then localStorage `bs:workspace-view`, then `FEATURE_CHAT_FIRST_WORKSPACE`.
- Settings → AI team (`AgentSettings`) is the admin panel for per-role models and modes.

### Evaluation

`apps/api/evals/` holds scenarios (`hotel_positioning.json`) and a harness that scores precision/recall of extracted knowledge, correction history, preservation of confirmed decisions and adversarial rejection through the real validation/commit path. Use `shadow` mode on real projects before enabling `apply`. LLM judges do not replace human review of strategic quality.

### Live pilot (2026-11-15)

`apps/api/tests/integration/test_pilot_intelligence.py` runs the whole loop with real models (OpenRouter: DeepSeek flash for curator, OCR, critic and research; DeepSeek pro for the Lead) on a **synthetic** hotel project in a throwaway database (`uv run pytest -m integration -s tests/integration/test_pilot_intelligence.py`). No real client project was used. It exercises: a four-message conversation with a correction and a trivial acknowledgement; a PDF with one native page and one image-only page; project retrieval; web research with citations; generating competing directions; critique and Lead reconciliation. Observed: facts captured and the correction recorded as a supersession (old tone kept, marked replaced); the trivial message gated out; the scanned page OCR'd with a separate visual-reading fragment; every source proposal carried a page and weaker document facts that disagreed with the user's statements were parked as proposals; research returned 8 cited findings from 12 sources plus honest gaps; the critic raised a real high-severity evidence concern which the Lead defended with a reasoned note, so it was surfaced to the user.

Defects the pilot found (all fixed, with regression tests where possible):

- A job timeout left the research note in `running` forever (the cancellation bypassed the failure handler).
- Reasoning models spend thinking tokens out of `max_tokens` even at low effort: a 500-token cap truncated JSON, and a fully consumed budget returned empty content that `ModelRouter.complete` silently skipped to slow fallback providers. Caps were raised, effort is set to low for planning/synthesis/reconciliation, and an empty reply now logs a warning with its `finish_reason`.
- Reconciliation on the pro model took ~150s, so the critique job budget is now 480s. The strong model's research synthesis took anywhere from 40s to over 240s (two 120s attempts both timed out), so the `research_analyst` default is now the flash model (admins can still pick the strong one), each LLM attempt is capped at 200s with one retry, source snippets are capped at 800 characters, and the research job budget is 600s; searches run concurrently, and an outage of every search backend retries instead of reporting "no sources".
- The test harness hook overrode explicit per-test timeouts; explicit markers now win. The pilot also asserts that no job is left queued or retrying.
- Source-analyst proposals can duplicate the same fact under two subjects (for example `target_market` and `primary_guests`); they are accepted independently today. Worth a dedupe pass if it proves noisy.

Not yet piloted: real client projects. Roll out by leaving the Memory Curator in `shadow` on real projects and comparing `GET /projects/{id}/knowledge-shadow` before enabling `apply`.

### Real-project shadow pilot (2026-11-15)

`apps/api/evals/shadow_pilot.py` replays an existing project's user messages through the real Memory Curator in `shadow` mode on a **backup copy** of the database (`DATABASE_URL=sqlite:///copy.db uv run python -m evals.shadow_pilot --projects <ids> --limit 25`). It never writes project knowledge and prints only aggregates (never message text). It ran on two projects from the local dev database: a real design project (20 messages) and the seeded demo project (25 messages). Results: 0 errors; 0 knowledge records written; every proposed operation carried a verbatim user quote; median latency 4-7s per message (max 19s); trivial acknowledgements were gated out (7 of 25 on the demo project); proposals clustered on 9 distinct subjects for 56 operations on the real project, so free-form subject slugs did not fragment knowledge.

Finding: roughly a third of the operations on the real project were `decision`s, which would have been auto-accepted as the user's words. Decisions are consequential, so the curator now holds every `decision` it extracts (and any revision of one) as a **proposal** for confirmation in chat; facts, constraints and preferences still apply directly (`tests/test_jobs_curator.py::test_decisions_from_chat_are_held_for_confirmation`).

Limits of this pilot: it measures safety and shape (quotes, volume, latency, fragmentation), not whether each extracted fact is right, which needs a human read of `GET /projects/{id}/knowledge-shadow` on the strategist's own projects. The project's brief had no structured fields, so there was no baseline to compare against (`already_known` was 0). Recommended rollout: leave the curator in `shadow` on the strategist's active projects for a week, review the report, then switch to `apply` per project.

### Full-workflow pilot on a real project (2026-11-15)

`apps/api/evals/full_pilot.py` runs the whole pipeline in **apply** mode through the real job queue and real models on a **backup copy** of the database (`DATABASE_URL=sqlite:///copy.db uv run python -m evals.full_pilot --project <id> --limit 20 --research "<generic market question>"`). It prints aggregates only. It was run three times on a real design project (20 user messages). Final run: every stage completed and all queued jobs succeeded with no errors. Curator (apply): 19 live records, 14 superseded, 1 decision held as a proposal and none auto-accepted; retrieval over 391 chunks with real Qwen embeddings; research returned 11 findings from 12 sources, all cited; two competing directions were generated; the critic raised 8 issues (5 high) and the Lead accepted 7 and defended 1, so the draft was held and the defended high issue was surfaced; approval was refused while a high issue was unresolved, and with override the decision was recorded as `user_confirmed` with the rejected alternative and its reason, and replacing the decision later flagged a dependent narrative as outdated without rewriting it.

Defects found on real data (fixed, with regression tests):

- Research planned four over-specific queries (including a neighbourhood from the project) that returned nothing, and the note was reported `done` with zero sources. The planner is now told to write 3-8 word generic queries and never to include client, hotel or project names or street-level locations, and an empty result falls back to the plain objective. Web queries are generated from project knowledge, so keep that instruction in mind for confidential projects.
- The Lead's reconciliation reply was cut off mid-string, JSON parsing failed, and all 8 issues silently stayed unresolved. The prompt now asks for `responses` first and compact edits, and `artifacts._json` salvages the complete items from a truncated reply.
- Evidence conflicts: see the real-document run above (equal-authority document facts no longer overwrite each other).
- Provider latency is erratic (the same reconcile call took 48s, then over 240s). `services/llm_retry.py` caps each attempt and retries once; it wraps the Lead, critic, curator and research calls. Job budgets: critique 900s, generation 420s, research 600s.
- One dropped connection to the embedding provider crashed the reindex. Embedding requests now retry transient errors and 429/5xx, and search falls back to keyword-only when embeddings are unavailable.

Revision variance (measured, then bounded in code): on the same 20 real messages the curator made 0 revisions in one run and 14 in another. A model's "this replaces that" judgement is too variable to apply silently, so an automatic revision now requires an explicit correction cue in the user's own message (`memory_curator.has_correction_cue`: "actually", "instead", "no longer", "rename", ...); otherwise the revision is held as a proposal for a yes/no in chat. Re-measured with two independent replays of the same real messages from a clean backup: the model proposed 2 and 4 revisions, but **0 were applied automatically in both runs** (only 1 of 20 messages had a cue) and all of them were held as proposals; the remaining difference (20 vs 17 live records) is ordinary extraction variance. Whether individual extracted facts are correct still needs a human read. The document pipeline was piloted live on a synthetic PDF (native + scanned page) and on a real uploaded image from the dev database (processed on a backup copy: vision-read, stored as one `visual` fragment, embedded, retrievable by visual search, and correctly yielding no knowledge proposals because it had no written text). A real multi-page document was also run live: the app's own PDF export of the real project's 15 outputs (239 pages), through the source pipeline on a backup copy. That run found three defects, now fixed: the pipeline silently stopped at 60 pages (now up to 500 pages are tracked per document, only expensive vision pages are capped per run at 40, and unfinished pages are reported as `pending` with `pages_done`/`pages_total` so the UI can say "Read 40 of 239 pages" and offer "Continue reading"); knowledge proposals were drawn only from the first ~14k characters (now up to four evenly sampled windows across the whole document); and equal-authority document facts that disagreed were silently superseding each other in read order (now an equal-authority `source_supported` clash is parked as a proposal for a person to choose, while a later user statement still wins). Final run: 239/239 pages, 413 fragments embedded, proposals cited pages 1-238 across the whole document. A client-supplied PDF has not been available to run.

**Rollout state (2026-11-15).** The Memory Curator defaults to `shadow`. At the owner's request it was switched to `apply` for the demo account (the setting is per user, so it covers all 10 of that account's projects) and the 20 existing user messages of the real "Morrow House Singapore" project were replayed through it: 0 errors, 22 records (20 accepted, 2 decisions held as proposals, 0 auto-accepted decisions, 0 supersessions). A full database backup was taken first (`apps/api/brandstack.pre-apply-backup-20261115.db`, gitignored). This real run found that `sync_brief` had replaced the project's 1,634-character prose brief with a field rendering; the code was fixed (prose is preserved, see Knowledge) and the real brief was restored from the backup with the knowledge block appended; every intermediate state is in the brief version history.

Revert: set the role back to `shadow` in Settings → AI team (or `PUT /agent-settings/memory_curator` with `mode: "shadow"`). To undo the replayed records, restore the backup file, or delete `knowledge_records`/`project_revisions` rows for project 91 and restore the brief from its version history.

### UI review (2026-11-15)

The chat-first workspace and project panel were reviewed from screenshots at 375, 768 and 1440 px: chat stays primary, the panel is a side column at 1440 and a dialog below 1024, tabs wrap without overflow, and conflict/approval/stale cards read clearly. One copy defect (approval sentences) was fixed.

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
- embeddings (semantic search via cosine similarity; legacy `DocumentChunk`)
- project intelligence (knowledge, jobs/events, agent roles, curator, source pipeline, research, critic, artifacts, hybrid retrieval — see above)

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
- settings (including AI team: per-agent model/provider/mode)
- chat-first workspace, project intelligence panel, artifact editor, upload tray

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
        ├── KnowledgeRecord (provenance, status, authority, supersession)  ┐
        ├── ProjectRevision (monotonic counter for stale-write checks)     │ Alembic-
        ├── Job (durable queue) · ProjectEvent (replayable log)            │ managed
        ├── SearchChunk (4-collection retrieval index) · SourcePage        │ tables
        ├── ResearchNote                                                   │
        ├── Artifact → ArtifactVersion · ArtifactDependency · ArtifactCritique ┘
        ├── ExportJob
        ├── AuditLog (per-user action logging)
        └── UsageRecord (token + cost tracking per LLM call)

AgentRoleSetting (per-user model/provider/mode for each agent role)
SkillMutationLog (Hermes skill change audit trail)
PromptTemplate (user-managed prompt overrides with versioning)
```

## Tech Stack

```text
Frontend: Next.js + Tailwind + shadcn/ui
Backend: FastAPI + LangGraph
Database: SQLite (WAL mode); Alembic migrations for new tables; Postgres planned (pgvector/tsvector, SKIP LOCKED queue)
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
