# AI Features

Detailed documentation of the AI subsystems beyond the base model router and context retrieval.

## Tool Calling (`app/services/tools.py`)

The AI can call tools mid-conversation when using an OpenAI-compatible provider (OpenAI, OpenRouter, DeepSeek, Qwen). Anthropic and mock providers skip tool calling.

### Available Tools

- **web_search** — DuckDuckGo HTML search for real-time information (competitor research, market trends, cultural references). Returns titles + snippets + URLs.
- **cross_project_search** — Searches across all of the user's projects for relevant outputs. Uses the existing `search_cross_project()` function (semantic search first, ILIKE fallback).
- **file_read** — Reads a project's source material or output document by ID. Returns the full text content.
- **vision_analyze** — Analyzes an image in detail using the model's vision capability. Accepts an image URL or base64 data URI.

### Flow

1. `chat_node` calls `ModelRouter.complete_with_tools()` (non-streaming) with tool definitions
2. If the model returns `tool_calls`, the tools are executed and results appended to messages
3. The model is called again with tool results (max 3 iterations)
4. Once no more tool calls are needed, the final response is streamed to the user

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
- Active templates are injected into the prompt builder in place of defaults
- Endpoint: `GET/POST/PUT/DELETE /prompt-templates`
