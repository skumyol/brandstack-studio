# Full User Flow

## 1. Account

User registers or logs in.

Auth uses httpOnly secure cookies (browser-based, no localStorage).

## 2. Settings

System defaults (NVIDIA, OpenRouter) work out of the box if env keys are set. Users can also add their own provider API keys:
- OpenAI
- Anthropic / Claude
- DeepSeek
- Qwen

Keys are encrypted at rest using Fernet symmetric encryption.

Users can also manage **prompt templates** — custom prompt overrides keyed by agent/step (e.g., `chat_brand_strategist`, `critique`). Templates support versioning and can be activated/deactivated.

## 3. Project Dashboard

User creates a branding project. Project types include hotel, retail, and place — each with its own workflow step template and brief fields. Projects can be personal or belong to an organization. Org projects are visible to all org members based on their role (owner, admin, member, viewer).

Dashboard features:
- Organization selector (switch between personal and org projects)
- Analytics stats (total projects, outputs, critiques, completion %)
- Progress bars per project
- Filters by status and project type

Organizations can upload or remove a studio logo and preview portal colors and welcome text in Settings. SVG, PNG, JPEG, WebP, and GIF logos are supported up to 2 MB. Logo uploads apply immediately; colors and welcome text use **Save branding**.

Organizations can define:
- **Style profiles** — per-org visual style (font, accent color, grid, margin) used in deck exports
- **Project templates** — reusable workflow steps and brief templates for new projects

## 4. Project Workspace

The workspace includes:
- **Workflow sidebar** — 16-step workflow with status tracking (not_started, active, blocked, completed). Steps can be reordered, added, or removed. Completing a step auto-generates a private draft summary for studio review.
- **Project brief editor** — structured field-based brief with markdown view. Supports version history with restore.
- **AI chat panel** — streaming chat with agent/model/provider selectors, tool call indicators, guided onboarding for new projects
- **Output library** — saved outputs with versioning, approval workflow, critique modes, inline editing, and a client-feedback inbox
- **Deck preview** — visual slide editor with inline editing, drag-reorder, bullet management
- **Source materials** — file uploads (images, PDFs) with metadata
- **Export actions** — PDF, Markdown, DOCX, Deck JSON, InDesign `.idjs`, IDML, PPTX

## 5. Chat

### 5a. Standard Chat

Backend injects into the prompt:
- BrandStack master prompt
- agent role persona
- workflow step instruction
- project brief
- step summaries (completed steps) and active step outputs
- smart chat history (recency-weighted relevance selection)
- user message

Chat runs through the **LangGraph workflow graph**: retrieve context → save user message → chat (with tool calling) → self-critique (for content-generating steps) → output validation.

### 5b. Agent Selection

Users can select from 10 agent personas or use **Auto (Intent)** mode:
- **Auto (Intent)** — classifies the user's message via keyword matching (fast) with LLM fallback, then auto-selects the best agent + workflow step
- **Hermes** — generalist agent with web search, file reading, vision, and cross-project memory. Available when `HERMES_ENABLED=true`. Mid-chat escalation: switch from a specialist to Hermes when the request needs tools or open-ended reasoning.

New accounts without saved provider keys show an explicit **Preview mode** notice. Auto uses clearly labeled example responses until a provider is configured. Provider settings opens in a separate tab so the current composer draft stays open; returning refreshes connection state. Failed connection checks have a retry and do not falsely claim preview mode. Stream metadata identifies sample responses even if the connection check is still loading.

### 5c. Model Selection

Users can select a specific provider+model or use **Auto (step-aware)** mode:
- **Auto** — `model_routing.py` resolves the best provider+model based on the workflow step's cognitive category (extraction, structured, strategy, critique, creative) and which provider keys are available. With the default `MODEL_ROUTING_POLICY=openrouter_first`, an OpenRouter key always wins; set `category` to route each step type to its specialist provider
- Each provider has strong and economy model tiers, selected by step category

### 5d. Tool Calling

When using an OpenAI-compatible provider, the AI can call tools mid-conversation:
- **web_search** — DuckDuckGo HTML search for real-time information
- **cross_project_search** — search across all user's projects for relevant outputs
- **file_read** — read a project's source material or output document by ID
- **vision_analyze** — analyze an image in detail using the model's vision capability

Tool calls are displayed in the chat UI with status indicators (running/done) and arguments. Maximum 3 tool iterations per turn.

### 5e. Brainstorm

Users can switch to Brainstorm mode for free-form ideation outside the guided workflow. Upload PDFs or images for AI visual analysis. Brainstorm outputs can be saved as project context for the brief and AI chats. Brainstorm runs through a simplified graph (no critique, no validation).

### 5f. Multimodal Attachments

Users can attach images or PDFs in chat for AI visual analysis. Attachments are sent inline as base64 to the model provider. Supported by providers with vision capability (GPT, Claude, NVIDIA Mistral Large, Qwen-VL). Multimodal runs through a dedicated graph node (no critique loop — attachments make critique less reliable).

### 5g. Self-Critique Loop

For content-generating steps (audience, positioning, brand_story, pillars, naming, experience_blueprint, design_sensory_cues, visual_identity_brief, deck_outline), the graph automatically:
1. Runs the response through `critique_node` (8-dimension scoring)
2. If any score is "weak", routes to `regenerate_node` which re-generates with critique feedback
3. Only one regeneration cycle per turn (no infinite loops)

### 5h. Output Validation

After response generation, `output_validator.py` checks:
- Banned words (generic luxury cliches)
- Per-step format rules (naming >= 2 options, positioning >= 2 routes, deck_outline JSON schema, etc.)
- Markdown structure (heading presence, minimum length)

Validation results are emitted as an SSE `validation` event to the frontend.

### 5i. Chat UX Features

- **Thread auto-title** — first user message becomes the thread title
- **Message pagination** — messages loaded in pages of 50 with "Load earlier messages"
- **Retry on failed stream** — retry button shown on error
- **Optimistic UI rollback** — failed sends remove the orphan user message
- **Streaming resume** — `GET /stream/resume` retrieves checkpoint state after disconnection

## 6. Output

User saves AI responses as structured output documents. Outputs are:
- Typed by workflow step (audience, positioning, etc.)
- Versioned (each save creates a new version)
- Indexed for semantic search (embeddings auto-generated on save)
- Eligible for critique, approval, and export

## 7. Critique

Two critique modes (also run automatically via self-critique loop):
- **Red Team** — adversarial review for strategic logic, specificity, audience relevance, cultural grounding, language quality, operational feasibility, client-facing risk
- **Internal** — constructive review for brief alignment, client readiness, internal consistency, feasibility, missing elements, risk areas, next steps

Critique results include per-dimension scores (strong/weak) and saved as `Critique` records linked to the output.

## 8. Export

User exports:
- **PDF** — searchable, paginated strategy document with embedded fonts, bilingual text, headings, lists, and tables. Download from Outputs → Export → PDF. Includes all project outputs, including private drafts.
- **Markdown** — raw markdown bundle
- **DOCX** — Word document with project name and all outputs
- **Deck JSON** — structured deck data for the visual editor
- **InDesign `.idjs`** — UXP script for an editable InDesign deck
- **IDML** — InDesign Markup Language for direct import
- **PPTX** — PowerPoint presentation with visual style (font, accent color from style profile)

Exports use the org's style profile when available. Export jobs are tracked in `ExportJob` records.

## 9. Approval Workflow

Outputs go through an approval process:
1. **Draft** → author submits for review
2. **Reviewed** → approver approves or rejects (with comments)
3. **Approved** or **Rejected**

All approval actions are tracked via `ApprovalRecord` with user, timestamp, and comments. Signed client decisions identify the client signer separately from studio reviewers.

Submitting a draft makes it visible through existing client review links. The sharing dialog lists exactly which outputs are visible. Drafts and automatically generated workflow summaries stay private. Saving changed content or titles on reviewed/approved/deck outputs returns the output to a private draft; the studio must submit the revision again. Saving unchanged text preserves the existing approval. A presenter explicitly applying a revision in a live room shares it for review and clears any earlier approval.

## 10. Client Workspace

Project owners can generate token-based client access links:
- **Viewer** — read-only access to reviewed/approved outputs
- **Commenter** — can submit feedback on individual outputs or general feedback

Clients access via `/client/{token}` — no login required. Links can have expiration dates. Feedback is stored as `FeedbackItem` records linked to the project. Comments use the feedback endpoint; approvals and change requests use signed-decision endpoints. Empty comments and comments on withdrawn drafts are rejected.

The studio's **Client feedback** view shows comments and decisions with output context, stakeholder, date, and follow-up status. New comments and decisions refresh through the existing SSE connection. The studio can mark feedback addressed or reopen it; this preserves the original client message. The inbox supports failure recovery, manual refresh, and filtering by items to address, addressed items, or all feedback.
