import json
import re
from pathlib import Path

AGENCY_STYLE = """
You are BrandStack Studio, a professional AI workspace for brand strategists.

House style:
- Be precise, elegant, and deck-ready.
- Avoid generic luxury language.
- Avoid empty words such as sanctuary, oasis, hidden gem, timeless elegance, seamless journey, immersive experience.
- Avoid overclaiming.
- Strategy before poetry.
- Project truth before metaphor.
- Operational feasibility before abstract experience language.
- For Chinese, avoid translationese and rigid four-character phrase stacking.
- For English, write naturally and professionally.
"""

_MASTER_PROMPT_PATH = Path(__file__).resolve().parent.parent.parent.parent.parent / "packages" / "prompts" / "brandstack-master.md"

def _load_master_prompt() -> str:
    try:
        content = _MASTER_PROMPT_PATH.read_text().strip()
        if content:
            return content
    except Exception:
        pass
    return AGENCY_STYLE

AGENTS = {
    "brand_strategist": "You are a senior brand strategist. Focus on positioning logic, brand architecture, audience relevance, and strategic clarity.",
    "hospitality_specialist": "You are a hospitality branding specialist. Focus on guest journey, service, operations, F&B, rooms, wellness, and feasibility.",
    "naming_director": "You are a naming director. Create routes, name options, rationales, risks, and bilingual alignment.",
    "verbal_identity_writer": "You are a verbal identity writer. Create refined English/Chinese copy that is natural, concise, and client-ready.",
    "experience_designer": "You are a brand experience designer. Translate strategy into spatial, sensory, service, programming, and collateral ideas.",
    "client_partner": "You are a senior client partner. Frame work for client understanding, decision-making, and approval.",
    "project_manager": "You are a branding project manager. Structure scope, feedback, decisions, actions, and timelines.",
    "red_team_critic": "You are a red-team critic. Challenge weak logic, generic language, overclaiming, cultural cliches, and unworkable ideas.",
    "layout_engineer": "You are a layout engineer. Translate deck JSON into structured layout and InDesign script logic.",
    "hermes": "You are Hermes, a generalist brand strategy agent. You have access to the full BrandStack skill bundle. Use step-specific instructions, tools, and cross-project knowledge to produce comprehensive, deck-ready outputs. Adapt your tone and depth to the workflow step."
}

STEP_AGENT_DEFAULTS: dict[str, str] = {
    "intake": "brand_strategist",
    "context_analysis": "brand_strategist",
    "audience": "brand_strategist",
    "brand_opportunity": "brand_strategist",
    "positioning": "brand_strategist",
    "brand_story": "verbal_identity_writer",
    "pillars": "brand_strategist",
    "naming": "naming_director",
    "experience_blueprint": "experience_designer",
    "design_sensory_cues": "experience_designer",
    "visual_identity_brief": "brand_strategist",
    "deck_outline": "client_partner",
    "critique": "red_team_critic",
    "client_review": "client_partner",
    "client_email": "client_partner",
    "final_handover": "project_manager",
}

STEP_TEMPERATURES = {
    "intake": 0.3,
    "context_analysis": 0.4,
    "audience": 0.5,
    "brand_opportunity": 0.6,
    "positioning": 0.5,
    "brand_story": 0.7,
    "pillars": 0.5,
    "naming": 0.7,
    "experience_blueprint": 0.5,
    "design_sensory_cues": 0.6,
    "visual_identity_brief": 0.5,
    "deck_outline": 0.4,
    "critique": 0.3,
    "client_review": 0.3,
    "client_email": 0.4,
    "final_handover": 0.3,
    "brainstorm": 0.8,
}

DEFAULT_TEMPERATURE = 0.4

def get_temperature(workflow_step: str) -> float:
    return STEP_TEMPERATURES.get(workflow_step, DEFAULT_TEMPERATURE)

_DECK_SCHEMA_PATH = Path(__file__).resolve().parent.parent.parent.parent.parent / "packages" / "schemas" / "brand-deck.schema.json"

def _load_deck_schema() -> str:
    try:
        return _DECK_SCHEMA_PATH.read_text().strip()
    except Exception:
        return ""

WORKFLOW_STEPS = [
    ("intake", "Project Intake"),
    ("context_analysis", "Context / Site Reading"),
    ("audience", "Audience & Persona Logic"),
    ("brand_opportunity", "Brand Opportunity"),
    ("positioning", "Positioning Routes"),
    ("brand_story", "Brand Story"),
    ("pillars", "Brand Pillars"),
    ("naming", "Naming / Tagline"),
    ("experience_blueprint", "Guest Experience Blueprint"),
    ("design_sensory_cues", "Design & Sensory Cues"),
    ("visual_identity_brief", "Visual Identity Brief"),
    ("deck_outline", "Deck Structure"),
    ("critique", "Critique"),
    ("client_review", "Client Review"),
    ("client_email", "Client Email"),
    ("final_handover", "Final Handover"),
]

WORKFLOW_TEMPLATES: dict[str, list[tuple[str, str]]] = {
    "hotel": WORKFLOW_STEPS,
    "retail": [
        ("intake", "Project Intake"),
        ("context_analysis", "Context / Market Reading"),
        ("audience", "Consumer & Persona Logic"),
        ("brand_opportunity", "Brand Opportunity"),
        ("positioning", "Positioning Routes"),
        ("brand_story", "Brand Story"),
        ("pillars", "Brand Pillars"),
        ("naming", "Naming / Tagline"),
        ("experience_blueprint", "Customer Journey Blueprint"),
        ("design_sensory_cues", "Design & Sensory Cues"),
        ("visual_identity_brief", "Visual Identity Brief"),
        ("deck_outline", "Deck Structure"),
        ("critique", "Critique"),
        ("client_review", "Client Review"),
        ("client_email", "Client Email"),
        ("final_handover", "Final Handover"),
    ],
    "place": [
        ("intake", "Project Intake"),
        ("context_analysis", "Context / Place Reading"),
        ("audience", "Stakeholder & Audience Logic"),
        ("brand_opportunity", "Brand Opportunity"),
        ("positioning", "Positioning Routes"),
        ("brand_story", "Brand Story"),
        ("pillars", "Brand Pillars"),
        ("naming", "Naming / Tagline"),
        ("experience_blueprint", "Place Experience Blueprint"),
        ("design_sensory_cues", "Design & Sensory Cues"),
        ("visual_identity_brief", "Visual Identity Brief"),
        ("deck_outline", "Deck Structure"),
        ("critique", "Critique"),
        ("client_review", "Client Review"),
        ("client_email", "Client Email"),
        ("final_handover", "Final Handover"),
    ],
}

def get_workflow_steps(project_type: str = "hotel") -> list[tuple[str, str]]:
    return WORKFLOW_TEMPLATES.get(project_type, WORKFLOW_STEPS)

BRIEF_TEMPLATES: dict[str, str] = {
    "hotel": """# Hotel Branding Brief

## Project
- Project name:
- Location:
- Client:
- Operator:
- Star rating / positioning:
- Opening date:

## Market
- Target market:
- Competitive set:
- Key differentiators:

## Audience
- Primary guests:
- Guest motivations:
- Decision triggers:

## Deliverables
- Brand strategy:
- Experience blueprint:
- Deck:
- Naming (if needed):

## Tone & Style
- Desired tone:
- Words to avoid:
- Reference materials:
""",
    "retail": """# Retail Branding Brief

## Project
- Brand name:
- Categories:
- Client:
- Market position:

## Consumer
- Target consumer:
- Consumer journey:
- Purchase triggers:

## Market
- Competitive landscape:
- Channel strategy:
- Key differentiators:

## Deliverables
- Brand strategy:
- Customer experience:
- Deck:

## Tone & Style
- Desired tone:
- Words to avoid:
- Reference materials:
""",
    "place": """# Place Branding Brief

## Project
- Place name:
- Location:
- Client / stakeholder:
- Scale (district / city / destination):

## Identity
- Historical context:
- Cultural assets:
- Key challenges:

## Audience
- Target audiences:
- Stakeholder map:
- Audience motivations:

## Deliverables
- Place brand strategy:
- Experience blueprint:
- Deck:

## Tone & Style
- Desired tone:
- Words to avoid:
- Reference materials:
""",
}

def get_brief_template(project_type: str = "hotel") -> str:
    return BRIEF_TEMPLATES.get(project_type, BRIEF_TEMPLATES["hotel"])

BRIEF_FIELDS: dict[str, list[dict]] = {
    "hotel": [
        {"section": "Project", "fields": [
            {"key": "project_name", "label": "Project name", "type": "text", "placeholder": "e.g. The Grand Hotel"},
            {"key": "location", "label": "Location", "type": "text", "placeholder": "e.g. Shanghai, Bund district"},
            {"key": "client", "label": "Client", "type": "text", "placeholder": "e.g. Acme Hospitality Group"},
            {"key": "operator", "label": "Operator", "type": "text", "placeholder": "e.g. Independent / Marriott / ..."},
            {"key": "positioning", "label": "Star rating / positioning", "type": "text", "placeholder": "e.g. 5-star luxury lifestyle"},
            {"key": "opening_date", "label": "Opening date", "type": "text", "placeholder": "e.g. Q3 2026"},
        ]},
        {"section": "Market", "fields": [
            {"key": "target_market", "label": "Target market", "type": "text", "placeholder": "e.g. Culturally curious affluent travelers"},
            {"key": "competitive_set", "label": "Competitive set", "type": "text", "placeholder": "e.g. The Opposite House, The Upper House"},
            {"key": "differentiators", "label": "Key differentiators", "type": "textarea", "placeholder": "What makes this project unique..."},
        ]},
        {"section": "Audience", "fields": [
            {"key": "primary_guests", "label": "Primary guests", "type": "textarea", "placeholder": "Who are the core guests?"},
            {"key": "guest_motivations", "label": "Guest motivations", "type": "textarea", "placeholder": "Why do they choose this hotel?"},
            {"key": "decision_triggers", "label": "Decision triggers", "type": "textarea", "placeholder": "What triggers the booking decision?"},
        ]},
        {"section": "Deliverables", "fields": [
            {"key": "deliverables", "label": "Required deliverables", "type": "textarea", "placeholder": "Brand strategy, experience blueprint, deck, naming..."},
        ]},
        {"section": "Tone & Style", "fields": [
            {"key": "desired_tone", "label": "Desired tone", "type": "textarea", "placeholder": "Intellectual, calm, contemporary..."},
            {"key": "words_to_avoid", "label": "Words to avoid", "type": "text", "placeholder": "sanctuary, oasis, hidden gem..."},
            {"key": "references", "label": "Reference materials", "type": "textarea", "placeholder": "Links, brands, images that inspire..."},
        ]},
    ],
    "retail": [
        {"section": "Project", "fields": [
            {"key": "brand_name", "label": "Brand name", "type": "text", "placeholder": "e.g. Atelier 23"},
            {"key": "categories", "label": "Categories", "type": "text", "placeholder": "e.g. Womenswear, accessories"},
            {"key": "client", "label": "Client", "type": "text", "placeholder": "e.g. Studio 23 Ltd."},
            {"key": "market_position", "label": "Market position", "type": "text", "placeholder": "e.g. Premium contemporary"},
        ]},
        {"section": "Consumer", "fields": [
            {"key": "target_consumer", "label": "Target consumer", "type": "textarea", "placeholder": "Who is the core consumer?"},
            {"key": "consumer_journey", "label": "Consumer journey", "type": "textarea", "placeholder": "Discovery → consideration → purchase..."},
            {"key": "purchase_triggers", "label": "Purchase triggers", "type": "textarea", "placeholder": "What drives the purchase?"},
        ]},
        {"section": "Market", "fields": [
            {"key": "competitive_landscape", "label": "Competitive landscape", "type": "textarea", "placeholder": "Key competitors and positioning..."},
            {"key": "channel_strategy", "label": "Channel strategy", "type": "text", "placeholder": "e.g. DTC online, flagship store"},
            {"key": "differentiators", "label": "Key differentiators", "type": "textarea", "placeholder": "What sets this brand apart..."},
        ]},
        {"section": "Deliverables", "fields": [
            {"key": "deliverables", "label": "Required deliverables", "type": "textarea", "placeholder": "Brand strategy, customer experience, deck..."},
        ]},
        {"section": "Tone & Style", "fields": [
            {"key": "desired_tone", "label": "Desired tone", "type": "textarea", "placeholder": "Refined, confident, accessible..."},
            {"key": "words_to_avoid", "label": "Words to avoid", "type": "text", "placeholder": "luxury, exclusive, premium..."},
            {"key": "references", "label": "Reference materials", "type": "textarea", "placeholder": "Links, brands, images that inspire..."},
        ]},
    ],
    "place": [
        {"section": "Project", "fields": [
            {"key": "place_name", "label": "Place name", "type": "text", "placeholder": "e.g. West Bund Cultural Corridor"},
            {"key": "location", "label": "Location", "type": "text", "placeholder": "e.g. Shanghai, Xuhui District"},
            {"key": "client_stakeholder", "label": "Client / stakeholder", "type": "text", "placeholder": "e.g. Xuhui District Government"},
            {"key": "scale", "label": "Scale", "type": "text", "placeholder": "e.g. District / city / destination"},
        ]},
        {"section": "Identity", "fields": [
            {"key": "historical_context", "label": "Historical context", "type": "textarea", "placeholder": "Key historical and cultural background..."},
            {"key": "cultural_assets", "label": "Cultural assets", "type": "textarea", "placeholder": "Museums, galleries, landmarks, institutions..."},
            {"key": "key_challenges", "label": "Key challenges", "type": "textarea", "placeholder": "What problems does the place brand solve?"},
        ]},
        {"section": "Audience", "fields": [
            {"key": "target_audiences", "label": "Target audiences", "type": "textarea", "placeholder": "Residents, visitors, investors, talent..."},
            {"key": "stakeholder_map", "label": "Stakeholder map", "type": "textarea", "placeholder": "Key stakeholders and their interests..."},
            {"key": "audience_motivations", "label": "Audience motivations", "type": "textarea", "placeholder": "What draws people to this place?"},
        ]},
        {"section": "Deliverables", "fields": [
            {"key": "deliverables", "label": "Required deliverables", "type": "textarea", "placeholder": "Place brand strategy, experience blueprint, deck..."},
        ]},
        {"section": "Tone & Style", "fields": [
            {"key": "desired_tone", "label": "Desired tone", "type": "textarea", "placeholder": "Grounded, aspirational, authentic..."},
            {"key": "words_to_avoid", "label": "Words to avoid", "type": "text", "placeholder": "vibrant, bustling, dynamic..."},
            {"key": "references", "label": "Reference materials", "type": "textarea", "placeholder": "Links, places, campaigns that inspire..."},
        ]},
    ],
}

def get_brief_fields(project_type: str = "hotel") -> list[dict]:
    return BRIEF_FIELDS.get(project_type, BRIEF_FIELDS["hotel"])

def brief_fields_to_markdown(fields_data: dict, project_type: str = "hotel") -> str:
    sections = get_brief_fields(project_type)
    lines = []
    for section in sections:
        lines.append(f"## {section['section']}")
        for field in section["fields"]:
            value = fields_data.get(field["key"], "")
            if value:
                lines.append(f"- {field['label']}: {value}")
        lines.append("")
    return "\n".join(lines)


def build_brief_generation_prompt(
    project_name: str,
    project_type: str,
    market: str,
    client_name: str,
    operator_name: str,
    chat_history: list[dict],
    existing_fields: dict,
    brainstorm_context: str = "",
) -> list[dict]:
    fields = get_brief_fields(project_type)
    field_keys = []
    for section in fields:
        for f in section["fields"]:
            field_keys.append(f["key"])

    system = _load_master_prompt() + "\n\nYou are filling in a structured project brief. Output ONLY a JSON object with these keys:\n" + json.dumps(field_keys) + "\n\nRules:\n- Fill every field you can infer from the conversation.\n- Use empty string for fields with no information.\n- Be concise and specific. No generic language.\n- Output valid JSON only, no markdown fences."

    chat_text = "\n\n".join([f"{m['role']}: {m['content']}" for m in chat_history[-20:]])
    existing_text = json.dumps(existing_fields, indent=2) if existing_fields else "{}"

    user_msg = f"""Project: {project_name}
Type: {project_type}
Market: {market}
Client: {client_name}
Operator: {operator_name}

Existing brief values:
{existing_text}

Brainstorm context:
{brainstorm_context or "No brainstorm context available."}

Conversation so far:
{chat_text}

Fill the brief fields based on the conversation and brainstorm context. Return JSON only."""

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user_msg},
    ]

STEP_INSTRUCTIONS = {
    "audience": "Create useful target audience segments for branding work. Avoid generic demographic-only personas..",
    "brand_opportunity": "Identify the strategic tension and define the brand opportunity that the project can uniquely own.",
    "brand_story": "Write a brand story that is strategic, evocative, and grounded. Identify the central narrative tension..",
    "client_email": "Draft clear, diplomatic client emails for branding projects. Clarify the desired outcome..",
    "client_review": "Convert client feedback into a structured revision plan. Separate subjective preference from strategic issue..",
    "context_analysis": "Translate site, market, culture, and competitive context into strategic implications.",
    "critique": "Review brand strategy, copy, naming, experience, or deck logic with a critical eye.",
    "deck_outline": "Create a client-ready presentation structure. Define the presentation objective..",
    "design_sensory_cues": "Turn brand values or pillars into design and sensory cues. For each value:.",
    "experience_blueprint": "Translate brand strategy into guest, visitor, or customer experience. Map the journey..",
    "final_handover": "Compile final deliverables, export files, and handover notes for the client and design team.",
    "intake": "Turn early project information into a clear project brief. Summarize the project in one paragraph..",
    "naming": "Develop naming routes, name options, rationales, and risk notes. Define naming criteria..",
    "pillars": "Build brand pillars that translate positioning into actionable principles. Define 3-5 pillars..",
    "positioning": "Create a focused brand positioning based on project truth, market gap, and audience relevance.",
    "visual_identity_brief": "Define the visual identity direction: typography, color, imagery, grid, and layout principles.",
}

def build_brainstorm_prompt(project_name: str, project_type: str, user_message: str, brainstorm_history: list[dict]) -> list[dict]:
    system = (
        "You are in brainstorming mode. The user is exploring ideas freely before committing to a structured brief.\n"
        "Rules:\n"
        "- Be conversational, curious, and generative.\n"
        "- Ask probing questions to draw out the user's vision.\n"
        "- Offer concrete ideas, not generic advice.\n"
        "- Connect ideas back to the project type (" + project_type + ") where relevant.\n"
        "- Don't structure output as a brief — keep it as a flowing conversation.\n"
        "- When the user is ready, suggest they save the brainstorm as context and generate a brief from it.\n"
    )
    history_text = ""
    if brainstorm_history:
        history_text = "\n\nPrevious brainstorm conversation:\n" + "\n".join(
            [f"{m['role']}: {m['content']}" for m in brainstorm_history[-12:]]
        )
    context = f"Project: {project_name} (type: {project_type}){history_text}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": context + "\n\nUser: " + user_message},
    ]


def build_chat_prompt(project_name: str, project_type: str, brief: str, agent: str, workflow_step: str, user_message: str, recent_outputs: str = "", brainstorm_context: str = "", chat_history: list[dict] = None, full_context: str = "") -> list[dict]:
    agent_instruction = AGENTS.get(agent, AGENTS["brand_strategist"])
    step_instruction = STEP_INSTRUCTIONS.get(workflow_step, "Help with this branding task.")
    system = (
        _load_master_prompt()
        + "\nCurrent agent:\n"
        + agent_instruction
        + "\n\nWorkflow step:\n"
        + workflow_step
        + " - "
        + step_instruction
        + "\n\nOutput rules:\n- Use clear Markdown.\n- State assumptions briefly if needed.\n- Give client-ready content.\n- Include risks/watchouts when useful.\n- Do not fabricate factual research, trademark status, or market data.\n- Reference prior conversation and saved outputs when relevant.\n"
    )

    # Build conversation messages from history (caller passes pre-selected history)
    conv_messages: list[dict] = []
    if chat_history:
        for m in chat_history:
            conv_messages.append({"role": m["role"], "content": m["content"]})

    context = f"""
Project:
- Name: {project_name}
- Type: {project_type}

Project brief:
{brief or "No project brief has been provided yet."}

{full_context or f"""Brainstorm context:
{brainstorm_context or "No brainstorm context available."}

Recent saved outputs:
{recent_outputs or "No saved outputs yet."}"""}
"""
    messages = [
        {"role": "system", "content": system + "\n\n" + context},
    ]
    if conv_messages:
        messages.extend(conv_messages)
    messages.append({"role": "user", "content": user_message})
    return messages

def build_critique_prompt(content: str, project_context: str, mode: str = "red_team") -> list[dict]:
    if mode == "internal":
        system = AGENCY_STYLE + "\n" + (
            "You are an internal reviewer. Focus on feasibility, client readiness, "
            "and alignment with the project brief. Be constructive and specific — "
            "flag what needs fixing before client presentation, not theoretical weaknesses. "
            "Prioritize actionable feedback the team can address immediately."
        )
        user = f"""
Project context:
{project_context}

Content to review internally:
{content}

Review against:
1. Brief alignment — Does this address what the client asked for?
2. Client readiness — Is this polished enough to present?
3. Internal consistency — Do the pieces fit together?
4. Feasibility — Can the team deliver on this?
5. Missing elements — What's absent that should be there?
6. Language quality — Is the writing clear and professional?
7. Risk areas — What might the client push back on?
8. Next steps — What should the team fix before presenting?

Score each dimension as: Strong, Medium, or Weak.

Output format:
## Scores
- Brief alignment: <Strong|Medium|Weak>
- Client readiness: <Strong|Medium|Weak>
- Internal consistency: <Strong|Medium|Weak>
- Feasibility: <Strong|Medium|Weak>
- Missing elements: <Strong|Medium|Weak>
- Language quality: <Strong|Medium|Weak>
- Risk areas: <Strong|Medium|Weak>
- Next steps: <Strong|Medium|Weak>

## Overall Assessment
## What's Working
## Needs Fixing Before Client
## Missing Elements
## Risk Areas
## Recommended Actions
"""
    else:
        system = AGENCY_STYLE + "\n" + AGENTS["red_team_critic"]
        user = f"""
Project context:
{project_context}

Content to critique:
{content}

Critique against:
1. Strategic logic
2. Project specificity
3. Audience relevance
4. Product truth
5. Cultural grounding
6. Operational feasibility
7. Language quality
8. Client-facing risk

Score each dimension as: Strong, Medium, or Weak.

Output format:
## Scores
- Strategic logic: <Strong|Medium|Weak>
- Project specificity: <Strong|Medium|Weak>
- Audience relevance: <Strong|Medium|Weak>
- Product truth: <Strong|Medium|Weak>
- Cultural grounding: <Strong|Medium|Weak>
- Operational feasibility: <Strong|Medium|Weak>
- Language quality: <Strong|Medium|Weak>
- Client-facing risk: <Strong|Medium|Weak>

## Overall Assessment
## What Works
## Critical Problems
## Strategic Logic Issues
## Language Issues
## Operational / Commercial Issues
## Client-facing Risks
## Recommended Revision Direction
## Suggested Rewrite
"""
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user}
    ]

VALID_SCORES = {"strong", "medium", "weak"}
EXPECTED_SCORE_KEYS = {
    "strategic_logic", "project_specificity", "audience_relevance",
    "product_truth", "cultural_grounding", "operational_feasibility",
    "language_quality", "client-facing_risk",
}

def parse_critique_scores(content: str) -> dict:
    scores: dict[str, str] = {}
    for line in content.split("\n"):
        m = re.match(r"-\s*(.+?):\s*(Strong|Medium|Weak)", line.strip(), re.IGNORECASE)
        if m:
            key = m.group(1).strip().lower().replace(" ", "_")
            val = m.group(2).strip().lower()
            if val in VALID_SCORES:
                scores[key] = val
    return scores

def validate_critique_scores(scores: dict) -> list[str]:
    """Validate parsed critique scores against expected schema. Returns error list."""
    errors = []
    if not scores:
        errors.append("No scores parsed from AI response")
        return errors
    missing = EXPECTED_SCORE_KEYS - set(scores.keys())
    if missing:
        errors.append(f"Missing score dimensions: {', '.join(sorted(missing))}")
    for key, val in scores.items():
        if val not in VALID_SCORES:
            errors.append(f"Invalid score value '{val}' for '{key}'")
    return errors


def build_step_summary_prompt(
    project_name: str,
    step_key: str,
    step_label: str,
    step_instruction: str,
    chat_history: list[dict],
    outputs: list[dict],
) -> list[dict]:
    """Build a prompt to summarize what was accomplished in a completed workflow step."""
    system = (
        AGENCY_STYLE
        + "\nYou are summarizing a completed workflow step for a branding project.\n"
        + "Your job is to compact the conversation and saved outputs into a clear, structured summary\n"
        + "that captures what was decided, produced, and any open questions.\n\n"
        + "Rules:\n"
        + "- Be concise but complete. Use Markdown headers and bullet points.\n"
        + "- Capture key decisions, not the full conversation.\n"
        + "- Note any open questions or unresolved items.\n"
        + "- Reference specific outputs by title if relevant.\n"
        + "- Do not fabricate content that wasn't in the conversation or outputs.\n"
    )

    conversation_text = ""
    if chat_history:
        conversation_text = "\n\n".join(
            [f"**{m['role'].title()}**: {m['content'][:2000]}" for m in chat_history]
        )

    outputs_text = ""
    if outputs:
        outputs_text = "\n\n".join(
            [f"### {o['title']} ({o['status']})\n{o['content_markdown'][:3000]}" for o in outputs]
        )

    user = f"""
Project: {project_name}
Workflow Step: {step_label} ({step_key})
Step Goal: {step_instruction}

## Conversation History
{conversation_text or "No conversation recorded for this step."}

## Saved Outputs
{outputs_text or "No outputs were saved for this step."}

---

Summarize what was accomplished in this workflow step. Use this structure:

## Summary
[2-3 sentence overview of what was done]

## Key Decisions
- [Bullet list of decisions made]

## Outputs Produced
- [Bullet list of outputs, with titles]

## Open Questions
- [Any unresolved items, or "None" if fully resolved]
"""
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
