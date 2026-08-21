# Roadmap — Beyond Phase 18

> **Status:** All phases 1–18 complete. This document proposes new features for the next development cycle.
> Last updated: 2025-07-13

---

## Phase 19 — Multi-Project Workspaces

**Goal:** Enable brand teams to manage multiple projects as a portfolio with cross-project insights.

### 19A — Project Groups & Dashboard
- **Project groups** — Group related projects (e.g., "Q3 Hotel Pitches") into portfolios. Filter dashboard by group.
- **Cross-project analytics** — Aggregate stats across projects: total outputs, avg critique scores, time-per-step, model usage breakdown.
- **Project templates from existing projects** — "Save as template" from a completed project (copies workflow steps, brief structure, output types).
- **Bulk actions** — Archive/close/export multiple projects at once.

### 19B — Cross-Project Knowledge Base
- **Shared asset library** — Logos, fonts, color palettes, tone-of-voice docs reusable across projects within an org.
- **Cross-project semantic search v2** — Search across all projects in an org (not just current project). Rank by relevance + recency.
- **Knowledge extraction** — Auto-extract key decisions, brand pillars, and positioning statements from completed projects into a reusable knowledge base.

---

## Phase 20 — Real-Time Collaborative Editing v2

**Goal:** Move from SSE notifications to true concurrent editing with conflict resolution.

### 20A — Operational Transform / CRDT Layer
- **WebSocket gateway** — Upgrade from one-way SSE to bidirectional WebSocket for real-time editing.
- **Conflict-free editing** — Implement CRDT (e.g., Yjs/Automerge) for output documents. Multiple users edit simultaneously without conflicts.
- **Presence indicators** — Show who's online, who's editing which output, cursor positions.
- **Edit history timeline** — Visual timeline of all edits across users with replay capability.

### 20B — Comments & Annotations
- **Inline comments** — Pin comments to specific paragraphs in output documents. Resolve/reply threads.
- **AI-assisted review comments** — AI suggests comments during review (e.g., "This claim needs a source", "Tone shifts mid-paragraph").
- **Comment notifications** — Push notifications when someone comments on your output.

---

## Phase 21 — Advanced AI Capabilities

**Goal:** Deepen AI intelligence with multi-step reasoning, visual generation, and adaptive workflows.

### 21A — Multi-Step Reasoning & Planning
- **AI project planner** — Given a brief, AI proposes a full project plan: which steps to run, in what order, with which models. User approves/edits.
- **Chain-of-thought visibility** — Show AI's reasoning steps in the UI before the final output. User can see "why" the AI made certain choices.
- **Comparative generation** — Generate the same output with 2–3 different models side-by-side. User picks the best one.
- **Adaptive workflow** — AI can skip steps it deems unnecessary for a given project type, or add custom steps.

### 21B — Visual Content Generation
- **Image generation integration** — Connect to DALL-E, Midjourney, or Stable Diffusion for mood boards, logo concepts, visual identity explorations.
- **Brand-aligned generation** — Use style profile (colors, fonts, grid) as constraints for image generation prompts.
- **Visual mood board** — AI-curated mood board from project brief, pulling from generated images + stock photos.
- **Deck slide generation** — AI generates actual slide layouts (not just text) with brand-aligned design.

### 21C — Fine-Tuned Brand Models
- **Brand-specific fine-tuning** — Fine-tune a small model on the org's past brand projects for brand voice consistency.
- **Style transfer** — Apply one project's brand voice to another project's content.
- **Brand compliance checker** — AI checks outputs against org's brand guidelines (tone, vocabulary, visual rules).

---

## Phase 22 — Enterprise & Scale

**Goal:** Production-grade reliability, security, and scale for enterprise deployments.

### 22A — Infrastructure
- **PostgreSQL migration path** — Optional PostgreSQL backend for high-concurrency deployments. SQLAlchemy abstraction makes this a config change.
- **Redis event bus** — Replace in-memory event bus with Redis pub/sub for multi-process deployments.
- **S3/file storage** — Replace local file storage with S3-compatible object storage for uploads and exports.
- **Docker Compose production config** — Full production Docker Compose with nginx, HTTPS, volume mapping, health checks.
- **Horizontal scaling** — Stateless API workers behind a load balancer. Session affinity for SSE connections.

### 22B — Security & Compliance
- **SSO/SAML** — Single sign-on integration for enterprise auth (Okta, Azure AD, Google Workspace).
- **RBAC v2** — Fine-grained role-based access control (per-project roles, per-output permissions).
- **Audit log export** — Export audit logs as CSV/JSON for compliance. Filter by user, action, date range.
- **Data residency** — Configurable data residency (which region's storage to use).
- **GDPR tools** — Data export (all user data as JSON), data deletion (cascade delete all user's projects, outputs, messages).

### 22C — Observability
- **Structured logging** — JSON logs with request IDs, user IDs, project IDs for correlation.
- **OpenTelemetry tracing** — Distributed tracing across API → LangGraph → Model Router → Provider.
- **Model cost tracking** — Per-project, per-user, per-model token usage and cost. Budget alerts.
- **Health dashboard** — System health page: DB connections, provider status, Hermes status, queue depth.

---

## Phase 23 — Client Experience

**Goal:** Transform client-facing interactions from static exports to interactive experiences.

### 23A — Interactive Client Portal
- **Branded client portal** — White-labeled portal where clients view project progress, review outputs, leave feedback.
- **Guided presentation mode** — Present outputs as a guided slideshow with AI narration. Client can pause and comment.
- **Client feedback loop** — Client leaves structured feedback (approve/reject/comment per output). Feedback flows back into the project as context for AI.
- **Client approval workflow v2** — Multi-stage approvals with digital signatures. Audit trail of who approved what and when.

### 23B — Live Presentation Tools
- **Real-time co-presentation** — Presenter controls the slide, clients see it in real-time via WebSocket. Presenter can see client reactions.
- **Live AI Q&A** — During presentation, client asks questions, AI generates answers from project context in real-time.
- **Instant revision** — Client says "can you make it more luxury?" during presentation, AI regenerates the slide on the spot.

---

## Phase 24 — Developer Platform

**Goal:** Open BrandStack as a platform for third-party integrations and extensions.

### 24A — API & Webhooks
- **Public API v2** — RESTful API with API keys, rate limiting, pagination. Full CRUD for projects, outputs, briefs, exports.
- **Webhooks** — Subscribe to events (output_created, project_completed, approval_given). Deliver to external systems.
- **API SDK** — TypeScript and Python SDKs for the public API.
- **OAuth2** — Third-party apps can authenticate via OAuth2 and access BrandStack on behalf of users.

### 24B — Plugin System
- **Custom workflow steps** — Third-party plugins can register custom workflow steps with their own AI prompts and processing logic.
- **Custom export formats** — Plugin registry for new export formats (e.g., Figma, Canva, Google Slides).
- **Custom AI tools** — Third-party tools that the AI can call during conversations (e.g., "check domain availability", "generate QR code").
- **Plugin marketplace** — Browse and install community plugins from within BrandStack.

---

## Priority Assessment

| Phase | Effort | Impact | Dependencies |
|-------|--------|--------|-------------|
| 19 — Multi-Project Workspaces | Medium | High | None |
| 20 — Collaborative Editing v2 | High | Medium | Phase 19 (shared asset library) |
| 21 — Advanced AI | High | High | None |
| 22 — Enterprise & Scale | High | Critical for enterprise | None |
| 23 — Client Experience | Medium | High (revenue) | None |
| 24 — Developer Platform | High | Medium (long-term) | Phase 22 (API infra) |

### Recommended order:
1. **Phase 22A (Infrastructure)** — Foundation for everything else
2. **Phase 19 (Multi-Project)** — High impact, medium effort
3. **Phase 21A (Multi-Step Reasoning)** — Differentiator
4. **Phase 23A (Client Portal)** — Revenue driver
5. **Phase 22B (Security)** — Enterprise readiness
6. **Phase 20 (Collab v2)** — Nice-to-have, high effort
7. **Phase 24 (Platform)** — Long-term play
