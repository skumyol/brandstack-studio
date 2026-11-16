# AI Features

Detailed documentation of the AI subsystems beyond the base model router and context retrieval.

## Tool Calling (`app/services/tools.py`)

The AI can call tools mid-conversation when using an OpenAI-compatible provider (OpenAI, OpenRouter, DeepSeek, Qwen). Anthropic and mock providers skip tool calling.

### Available tools and role assignment

`agent_tool_policy.py` is the application-owned capability map. The settings API exposes each role's `tools` list; studio prompt overrides cannot grant capabilities.

| Role | Capabilities | Execution |
|---|---|---|
| Lead Strategist (all chat personas) | `search_project`, `file_read`, `cross_project_search`, `web_search`, `vision_analyze`, `request_research` | Bounded tool planning before the final chat answer |
| Strategy Critic | `search_project`, `file_read` | Artifact critique checks evidence in the current project; automatic scoring remains a supplied-input pass |
| Research Analyst | `web_search` | Fixed research pipeline enforces `TaskSpec.allowed_tools` and query budget |
| Source Analyst | `vision_analyze` | Source pipeline supplies document pages; chat vision uses this role's model and instructions |
| Memory Curator | None | Latest-message extraction with existing records supplied |
| Embeddings | None | Vector encoding, no conversational prompt |

- **web_search** tries configured Tavily, Brave, OpenRouter web search, then DuckDuckGo. Results are snippets and URLs, not verified full reports. Queries must omit confidential project details.
- **search_project** returns bounded excerpts with collection, ref_type/ref_id, page, authority and locator. A source/output id can feed a subsequent **file_read**, which returns up to 5,000 characters. Other result types remain searchable excerpts, not file ids.
- **cross_project_search** finds accessible past work as precedent, not evidence about the active client.
- **vision_analyze** uses the configured Source Analyst and preserves its custom instructions. Disabling that role disables chat image analysis too.
- **request_research** creates an approval-pending task; it never reports research as completed. Disabled research creates no task.

### Flow

Streaming and non-streaming chat share `gather_tool_evidence()`. On supported providers, a tool-only planning pass decides whether supplied context is sufficient. There is no English-keyword gate, so short follow-ups and Chinese requests can retrieve evidence too. The planner is instructed to return `READY` without drafting when no tool is needed.

The loop observes each batch before choosing dependent calls. It allows at most three calls total and three planning rounds, within a 90-second wall-clock budget. Duplicate calls are skipped; research delegation ends the loop. Arguments are validated against the advertised JSON schemas, tools are checked against role/task allowlists, and project access is checked at execution. Research task creation requires editor access. Results are length-limited JSON-labelled untrusted data, kept out of the system instruction layer. Planning failure or timeout preserves completed evidence and tells final generation which checks remain incomplete.

Final generation is separate from planning and streams normally on the streaming route. This adds a planning request on supported providers even when no lookup is needed. Unsupported providers and offline preview retain supplied-context generation. The research pipeline uses anonymised planned fallback queries within the same query budget; it never falls back to sending the raw private objective to web search.

### SSE Events

- `tool_call` — emitted when a tool is invoked (tool name + arguments)
- `tool_result` — emitted when a tool completes (tool name + truncated result)

### Frontend

ChatPanel displays tool call indicators with:
- Tool name and status (running/done)
- Collapsible arguments view
- Result preview

## Intent Classification (`app/services/intent_classifier.py`)

Auto-routes user messages to the best agent + workflow step without requiring the user to manually select.

### How It Works

1. **Keyword matching (fast)** — An ordered keyword list maps to (agent, workflow_step) pairs. First match wins. Bilingual (English + Chinese keywords).
2. **LLM fallback** — When keyword matching is ambiguous or returns no match, an LLM call classifies the message into an agent + step using the available agent/step lists.

### Endpoint

`POST /intent/classify` — accepts a message string, returns `{agent, workflow_step}`.

### Frontend

"Auto (Intent)" agent option in ChatPanel — classifies the message before sending, shows a "Classifying..." indicator while the classification is in progress.

## Output Validation (`app/services/output_validator.py`)

Checks AI-generated content against expected format per workflow step, running after response generation in `chat_node` and `multimodal_node`.

### Validation Rules

- **Banned words**: Generic luxury cliches flagged ("sanctuary", "oasis", "hidden gem", "timeless elegance", "seamless journey", "immersive experience")
- **Per-step rules**:
  - Naming: >= 2 name options
  - Positioning: >= 2 strategic routes
  - Deck outline: Valid JSON schema (slides array with type, title, bullets)
  - Client email: Has greeting and signoff
  - Critique: All 8 dimensions scored
- **Structure checks**: Markdown heading presence, minimum length, required sections

### Result

`ValidationResult` dataclass with `valid`, `errors`, `warnings`, `missing_sections`. Emitted as an SSE `validation` event to the frontend.

## Self-Critique Loop

Automatic critique and regeneration cycle built into the LangGraph workflow graph.

### Flow

1. After `chat_node` completes, content-generating steps route to `critique_node`
2. `critique_node` runs an 8-dimension critique via the model (Red Team mode)
3. If any dimension scores "weak" and the response hasn't already been regenerated, routes to `regenerate_node`
4. `regenerate_node` re-generates the response with critique feedback appended to context
5. Only one regeneration cycle per turn (no infinite loops)

### Content-Generating Steps

```text
audience, brand_opportunity, positioning, brand_story, pillars,
naming, experience_blueprint, design_sensory_cues,
visual_identity_brief, deck_outline
```

Non-content steps (intake, context_analysis, client_review, client_email, final_handover, brainstorm) skip the critique loop.

## Model Routing (`app/services/model_routing.py`)

Task-aware auto-selection of provider and model based on the workflow step's cognitive category.

### Step Categories

| Category | Steps | Description |
|----------|-------|-------------|
| extraction | intake, context_analysis, client_review, final_handover | Factual summarisation, low reasoning |
| structured | deck_outline, client_email | Needs JSON or structured output |
| strategy | audience, brand_opportunity, positioning, brand_story, pillars, naming, experience_blueprint, design_sensory_cues, visual_identity_brief | Deep reasoning, positioning logic |
| critique | critique | Analytical red-teaming |
| creative | brainstorm | High-temperature ideation |

### Model Tiers

Each provider has a "strong" model (deep reasoning) and an "economy" model (cheaper/faster):

| Provider | Strong | Economy |
|----------|--------|---------|
| nvidia | mistral-large-3-675b | mistral-medium-3.5-128b |
| openrouter | deepseek-v4-pro | deepseek-v4-pro |
| openai | gpt-4.1 | gpt-4.1-mini |
| anthropic | claude-3-5-sonnet | claude-3-5-sonnet |
| deepseek | deepseek-reasoner | deepseek-chat |
| qwen | qwen-max | qwen-plus |

### Routing Policy

`MODEL_ROUTING_POLICY` decides which provider Auto picks:

- **`openrouter_first`** (default): if the user has an OpenRouter key, Auto always uses it, which means one bill, one rate-limit pool, and predictable cost. Without an OpenRouter key, Auto uses the category order below.
- **`category`**: Auto uses the category order below, sending each step type to its specialist provider whenever that key exists.

An explicit provider/model choice in the picker always bypasses the policy.

### Provider Priority by Category

- **strategy**: OpenAI > Anthropic > NVIDIA > Qwen > DeepSeek > OpenRouter
- **critique**: Anthropic > OpenAI > NVIDIA > DeepSeek > Qwen > OpenRouter
- **extraction**: DeepSeek > Qwen > NVIDIA > OpenAI > OpenRouter
- **structured**: OpenAI > DeepSeek > Qwen > NVIDIA > OpenRouter
- **creative**: NVIDIA > Anthropic > OpenAI > Qwen > DeepSeek > OpenRouter

### Resolution

When `provider="auto"` or `model="auto"`, `resolve_model()` picks the first available provider from the category's priority list, then selects the appropriate tier. When `agent="hermes"`, returns `("hermes", "hermes-general")` — Hermes manages its own provider.

## Prompt Templates (`app/routers/prompt_templates.py`)

User-managed prompt overrides with versioning.

- Users can create custom prompts keyed by agent/step (e.g., `chat_brand_strategist`, `critique`)
- Templates support versioning and can be activated/deactivated
- Active step templates are layered over the built-in playbook in the prompt builder
- Endpoint: `GET/POST /prompt-templates`, `PATCH/DELETE /prompt-templates/{id}`

## Agent roles and model configuration

Each LLM capability has a role resolved per user from `agent_role_settings` (Settings → AI team): `conversation_agent` (Lead Strategist), `memory_curator`, `source_analyst` (vision/OCR), `research_analyst`, `strategy_critic`, `embedding`. The admin picks provider/model per role, enables or disables it, and sets `off|shadow|apply` for roles that change project state. Defaults: workers on DeepSeek via OpenRouter, embeddings on Qwen3 Embedding 8B, conversation on `auto` routing until a frontier model (for example Kimi K3.1 Pro) is chosen. Provider keys stay under Settings → Provider keys. See `docs/architecture.md` → Project Intelligence for behaviour and guarantees.

### Role instructions and prompt engineering

AI team uses a compact list with one role editor open at a time. Drafts stay in place when switching roles; save and discard affect only that role. Model, run mode, and additional instructions save together. Restore defaults resets the model, mode, and instructions for that role. These settings belong to the signed-in user and apply across their projects.

Each language-model role exposes its default behaviour and accepts up to 6,000 characters of additional instructions (tone, priorities, examples, or evaluation criteria). Defaults are defined in `app/services/agent_prompts.py` and shared by Settings and execution. Additional instructions are stored in `AgentRoleSetting.options_json.prompt_instructions`; existing options are preserved on save. They are layered into the system prompt for conversations (including brainstorm, regeneration, multimodal, and Hermes), artifact drafting and reconciliation, memory curation, source analysis, research planning/synthesis, and critique. Task schemas and evidence rules remain in effect. Embeddings have no language prompt.

Workflow-specific overrides remain under Prompts and apply to the selected step's playbook. Default conversation principles in `packages/prompts/brandstack-master.md` now distinguish evidence from hypotheses and approval from suggestion, require strategic differences between routes, and connect recommendations to project truth and trade-offs.

### Design guidance and validation

The role prompts define purpose, evidence boundaries, useful examples, stopping rules and task-specific output contracts. Chat personas add domain judgement (for example naming territory, pronunciation and legal-verification boundaries) rather than only a title. General behaviour lives in `agent_prompts.py`, capability guidance in `agent_tool_policy.py`, personas in `prompts.py`, and shared conversation principles in `packages/prompts/brandstack-master.md`. Workflow playbooks remain generated from their canonical commands.

This applies the official guidance to use focused tools, meaningful bounded results, clear descriptions, simple workflows and verifiable evaluations: [Writing effective tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents) and [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents). No provider/model defaults change.

`tests/test_agent_tools.py` exercises dependent search/read, ready-without-tools, role/task denial, schema validation, cross-user isolation, timeouts, duplicate suppression, budget limits, approval-pending delegation, streaming/non-streaming execution, critic lookup and Source Analyst routing. `test_research.py` covers permission/budget enforcement and anonymised fallback. These are deterministic execution checks; they do not establish live-model answer quality or latency. Run a credentialed pilot for those measurements.
