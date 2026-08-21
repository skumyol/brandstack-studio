# BrandStack Studio

A full-stack starter repo for a specialized AI workspace for brand strategists.

BrandStack Studio includes:
- FastAPI backend
- Next.js frontend
- user login/register
- per-user encrypted API keys for NVIDIA, OpenRouter, DeepSeek, OpenAI, Anthropic, Qwen
- multi-provider model router with fallback chain (NVIDIA → OpenRouter → DeepSeek)
- LangGraph workflow orchestration with streaming SSE
- tiered context retrieval with token budgets and step summaries
- 10 agent personas (brand strategist, hospitality specialist, naming director, Hermes generalist, etc.)
- 16-step hotel branding workflow with project type-specific templates
- model selector
- project dashboard
- workflow-aware AI chat with multimodal attachments
- brainstorm mode
- saved outputs with versioning
- red-team critique + internal critique mode
- auto-summarization of completed workflow steps
- Markdown, DOCX, Deck JSON, InDesign `.idjs`, IDML, and PPTX export
- organizations with team permissions (owner, admin, member, viewer)
- client workspace with token-based access and feedback
- output approval workflow (submit → review → approve/reject)
- per-org style profiles for deck exports
- project templates with reusable workflow steps

This is a development scaffold, not a production-complete app.

## Product Logic

BrandStack is workflow-first, chat-second.

```text
Project Brief
→ Context Analysis
→ Audience
→ Positioning
→ Brand Story
→ Brand Pillars
→ Experience Blueprint
→ Design / Sensory Cues
→ Deck Outline
→ Critique
→ Export
```

Every AI response belongs to:
- a project
- a workflow step
- an agent role
- a model/provider
- project memory
- a saveable output object

## Local Setup

### Backend

```bash
cd apps/api
uv sync --extra dev
source .venv/bin/activate
cp ../../.env.example .env
python -m app.seed
uvicorn app.main:app --reload --port 9876
```

Docs:

```text
http://localhost:9876/docs
```

### Frontend

```bash
cd apps/web
pnpm install
cp ../../.env.example .env.local
pnpm dev
```

Open:

```text
http://localhost:4567
```

## Demo Login

After seeding:

```text
Email: demo@brandstack.dev
Password: password123
```

Default provider is NVIDIA (if `NVIDIA_API_KEY` is set). OpenRouter is seeded as fallback.

## Full User Flow

1. Register or log in.
2. Go to Settings and add model provider API keys, or use mock mode.
3. Create a hotel branding project.
4. Fill the project brief.
5. Open the project workspace.
6. Choose workflow step, agent, provider, and model.
7. Chat with BrandStack.
8. Save useful responses as output documents.
9. Run red-team or internal critique on outputs.
10. Submit outputs for review, approve or reject with comments.
11. Export Markdown, DOCX, Deck JSON, InDesign `.idjs`, IDML, or PPTX.
12. Generate client access links for external stakeholders to view and comment.

## Production Hardening

- ~~httpOnly cookie auth instead of localStorage token~~ ✅
- ~~managed secrets for API keys~~ ✅
- ~~audit logs~~ ✅
- ~~billing/rate limits~~ ✅
- ~~organization / team permissions (Phase 14)~~ ✅
- file upload ingestion (Phase 12)

## AI Intelligence Improvements

- ~~Task-aware temperature (fixed 0.4 everywhere — should vary by step type)~~ ✅
- ~~JSON mode for structured outputs (eliminates manual fence-stripping)~~ ✅
- ~~Inject deck schema into `deck_outline` prompt~~ ✅
- ~~Task-aware model routing (cheap models for extraction, strong models for strategy)~~ ✅
- ~~Self-critique loops in LangGraph (generate → critique → regenerate if weak)~~ ✅
- ~~Semantic cross-project search (replace ILIKE with embeddings)~~ ✅
- ~~Smart chat history selection (replace naive last-12-messages)~~ ✅
- ~~Output validation layer (check format compliance per step type)~~ ✅
- ~~Migrate brainstorm + multimodal endpoints to LangGraph~~ ✅
- ~~Intent classification / structured routing~~ ✅
- ~~Prompt version management~~ ✅

## Known Gaps

See `docs/architecture.md` → "Known Gaps" for full details:

- **RAG**: ~~Keyword-based ILIKE only~~ ✅ (semantic search via embeddings, ILIKE fallback); ~~no incremental indexing~~ ✅ (chunk-based with content hash skip)
- **Session**: ~~No graph checkpointer~~ ✅ (AsyncSqliteSaver in production, MemorySaver fallback for tests); ~~no streaming resume~~ ✅ (GET /stream/resume); ~~no server-side session state~~ ✅ (thread_id config)
- **Document Memory**: ~~No file storage~~ ✅; ~~no document chunking~~ ✅ (1000-char overlapping chunks); ~~no brief version history~~ ✅ (BriefVersion with restore)
- **Chat UX**: ~~Retry on failed stream~~ ✅, ~~Message pagination~~ ✅, ~~Optimistic UI rollback~~ ✅, ~~Thread auto-title~~ ✅
- **Collaboration**: ~~No real-time multi-user editing~~ ✅ (SSE event bus + output change notifications)
