"""Output validation layer — checks AI-generated content against expected format per workflow step.

Validates structure, completeness, and style compliance before outputs are saved
or presented to the user. Reuses existing validators (deck schema, critique scores)
and adds new per-step-type rules.
"""
from __future__ import annotations

import re
import json
from dataclasses import dataclass, field


# Kept in step with the house style in packages/prompts/brandstack-master.md.
BANNED_WORDS = [
    "sanctuary", "oasis", "hidden gem", "timeless elegance",
    "seamless journey", "immersive experience", "world-class", "unparalleled",
    "nestled", "haven", "unique blend", "curated", "elevated",
    "delve", "tapestry", "a testament to", "serves as a", "stands as a",
]
# Whole words only, so "haven" does not match "haven't".
_BANNED_PATTERNS = [
    (word, re.compile(rf"(?<![\w'’-]){re.escape(word)}(?![\w'’])", re.IGNORECASE))
    for word in BANNED_WORDS
]

# Steps whose replies are always checked when they look like a deliverable
VALIDATED_STEPS = {
    "audience", "brand_opportunity", "positioning", "brand_story", "pillars",
    "naming", "experience_blueprint", "design_sensory_cues",
    "visual_identity_brief", "deck_outline", "client_email", "critique",
}

DELIVERABLE_MIN_CHARS = 600

# Steps that generate substantive content (not just processing/review)
CONTENT_GENERATING_STEPS = {
    "audience", "brand_opportunity", "positioning", "brand_story",
    "pillars", "naming", "experience_blueprint", "design_sensory_cues",
    "visual_identity_brief", "deck_outline",
}


def looks_like_deliverable(content: str, workflow_step: str = "") -> bool:
    """Heuristic: is this reply a full step deliverable rather than a quick answer?

    Conversational replies ("Route B is stronger because…") should not be
    scored, validated, or regenerated against the full deliverable format.
    """
    text = (content or "").strip()
    if not text:
        return False
    if workflow_step == "client_email":
        return bool(re.search(r"^\s*\**subject\**\s*:", text, re.IGNORECASE | re.MULTILINE))
    if len(text) < DELIVERABLE_MIN_CHARS:
        return False
    has_heading = bool(re.search(r"^#{1,3}\s", text, re.MULTILINE))
    has_table = bool(re.search(r"^\s*\|.+\|\s*$", text, re.MULTILINE))
    return has_heading or has_table


def should_validate(workflow_step: str, content: str) -> bool:
    return workflow_step in VALIDATED_STEPS and looks_like_deliverable(content, workflow_step)


@dataclass
class ValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    missing_sections: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "missing_sections": self.missing_sections,
        }


def _check_markdown_structure(content: str) -> list[str]:
    """Check that content has basic Markdown structure."""
    errors = []
    if not content or not content.strip():
        errors.append("Content is empty")
        return errors
    if not re.search(r"^#{1,6}\s", content, re.MULTILINE):
        errors.append("No Markdown headings found — output should be structured with headings")
    return errors


def _check_banned_words(content: str) -> list[str]:
    """Check for banned cliché and machine-sounding words (whole words only)."""
    found = [word for word, pattern in _BANNED_PATTERNS if pattern.search(content)]
    if found:
        return [f"Banned words detected: {', '.join(found)}"]
    return []


def _check_min_length(content: str, min_chars: int = 200) -> list[str]:
    """Check minimum content length."""
    if len(content.strip()) < min_chars:
        return [f"Content is too short ({len(content.strip())} chars, minimum {min_chars})"]
    return []


def _check_naming_output(content: str) -> tuple[list[str], list[str]]:
    """Naming outputs should contain at least 2 name options with rationale."""
    errors = []
    missing = []
    # Look for option patterns: numbered lists, bullet points with names
    option_patterns = [
        r"(?:^|\n)\s*(?:\d+\.|[-*•])\s+.+",  # numbered or bulleted items
        r"(?:^|\n)\s*Option\s*\d+",  # "Option 1", "Option 2"
        r"(?:^|\n)\s*Route\s*\d+",  # "Route 1", "Route 2"
    ]
    options_found = 0
    for pattern in option_patterns:
        matches = re.findall(pattern, content)
        options_found = max(options_found, len(matches))

    if options_found < 2:
        missing.append("At least 2 name/option candidates with rationale")
    return errors, missing


def _check_positioning_output(content: str) -> tuple[list[str], list[str]]:
    """Positioning should contain distinct routes."""
    missing = []
    route_patterns = [
        r"(?:^|\n)\s*Route\s*\d+",
        r"(?:^|\n)\s*Option\s*\d+",
        r"(?:^|\n)\s*(?:\d+\.|[-*•])\s+.+",
    ]
    routes_found = 0
    for pattern in route_patterns:
        matches = re.findall(pattern, content)
        routes_found = max(routes_found, len(matches))

    if routes_found < 2:
        missing.append("At least 2 distinct positioning routes")
    return [], missing


def _check_deck_outline(content: str) -> tuple[list[str], list[str]]:
    """Deck outline: either a slide-by-slide Markdown table or deck-schema JSON."""
    errors = []
    missing = []

    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    if cleaned.startswith("{"):
        try:
            deck = json.loads(cleaned)
        except json.JSONDecodeError:
            errors.append("Deck outline JSON is not valid")
            return errors, missing
        from app.services.deck import validate_deck
        errors.extend(validate_deck(deck))
        if not deck.get("slides"):
            missing.append("At least one slide in the deck")
        return errors, missing

    # Markdown deliverable: count table body rows (exclude header + separator)
    table_rows = [
        line for line in content.splitlines()
        if re.match(r"^\s*\|.+\|\s*$", line) and not re.match(r"^\s*\|[\s:|-]+\|\s*$", line)
    ]
    if len(table_rows) - 1 < 3:
        missing.append("Slide-by-slide structure (at least 3 slides)")
    return errors, missing


def _check_client_email(content: str) -> tuple[list[str], list[str]]:
    """Client email should have greeting, body, and sign-off."""
    missing = []
    content_lower = content.lower()

    has_greeting = bool(re.search(r"(dear|hi\s+\w+|hello|greetings)", content, re.IGNORECASE))
    has_signoff = bool(re.search(r"(regards|sincerely|best|cheers|thank|thanks)", content, re.IGNORECASE))

    if not has_greeting:
        missing.append("Email greeting (Dear/Hi/Hello)")
    if not has_signoff:
        missing.append("Email sign-off (Regards/Best/Thanks)")

    return [], missing


def _check_critique(content: str) -> tuple[list[str], list[str]]:
    """Critique should contain all 8 score dimensions."""
    from app.services.prompts import parse_critique_scores, validate_critique_scores, EXPECTED_SCORE_KEYS
    scores = parse_critique_scores(content)
    validation_errors = validate_critique_scores(scores)
    missing_keys = EXPECTED_SCORE_KEYS - set(scores.keys())
    return validation_errors, list(missing_keys)


def validate_output(workflow_step: str, content: str, project_type: str = "hotel") -> ValidationResult:
    """Validate AI-generated output against expected format for the workflow step.

    Args:
        workflow_step: The workflow step key (e.g. "naming", "positioning", "deck_outline")
        content: The AI-generated content to validate
        project_type: The project type (hotel, retail, place)

    Returns:
        ValidationResult with errors, warnings, and missing sections
    """
    result = ValidationResult(valid=True)

    # General checks for all content
    # Emails are plain prose by design; every other deliverable needs headings.
    if workflow_step == "client_email":
        structure_errors = [] if (content or "").strip() else ["Content is empty"]
    else:
        structure_errors = _check_markdown_structure(content)
    result.errors.extend(structure_errors)

    banned = _check_banned_words(content)
    result.warnings.extend(banned)

    # Step-specific checks
    step_errors: list[str] = []
    step_missing: list[str] = []

    if workflow_step == "naming":
        step_errors, step_missing = _check_naming_output(content)
    elif workflow_step == "positioning":
        step_errors, step_missing = _check_positioning_output(content)
    elif workflow_step == "deck_outline":
        step_errors, step_missing = _check_deck_outline(content)
    elif workflow_step == "client_email":
        step_errors, step_missing = _check_client_email(content)
    elif workflow_step == "critique":
        step_errors, step_missing = _check_critique(content)
    elif workflow_step in ("brand_story",):
        length_errors = _check_min_length(content, min_chars=200)
        step_errors.extend(length_errors)
    elif workflow_step in ("brand_opportunity", "pillars", "audience",
                            "experience_blueprint", "design_sensory_cues",
                            "visual_identity_brief"):
        step_errors.extend(_check_min_length(content, min_chars=150))

    result.errors.extend(step_errors)
    result.missing_sections.extend(step_missing)

    # Determine validity
    result.valid = len(result.errors) == 0

    return result


def validate_reply(workflow_step: str, content: str, project_type: str = "hotel", *, user_message: str = "") -> ValidationResult:
    """Validate a chat reply proportionally to what it is.

    Full deliverables get the step's structural checks; conversational replies
    only get the banned-language check, so a short answer is never flagged for
    "missing sections" it was never meant to have.
    """
    from app.services.model_routing import is_analytical_question
    if not is_analytical_question(user_message) and should_validate(workflow_step, content):
        return validate_output(workflow_step, content, project_type)
    result = ValidationResult(valid=True)
    result.warnings.extend(_check_banned_words(content or ""))
    return result
