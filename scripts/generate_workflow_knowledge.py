#!/usr/bin/env python3
"""
Source-of-truth generator: reads canonical command .md files and generates
derived artifacts (STEP_INSTRUCTIONS for prompts.py, step playbooks for the
chat prompt, SKILL.md for Hermes).

Canonical source: packages/workflow-commands/*.md
Generated outputs:
  1. apps/api/app/services/prompts.py — STEP_INSTRUCTIONS dict (one-line summary,
     used in UI guidance and step summaries)
  2. packages/prompts/steps/*.md — step playbooks (purpose, inputs, process,
     quality bar, output format) injected into the chat system prompt
  3. packages/hermes-skills/brandstack/*.md — SKILL.md files (full command content)

Usage:
  python scripts/generate_workflow_knowledge.py          # generate both
  python scripts/generate_workflow_knowledge.py --check   # check for drift
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
COMMANDS_DIR = REPO_ROOT / "packages" / "workflow-commands"
PROMPTS_PY = REPO_ROOT / "apps" / "api" / "app" / "services" / "prompts.py"
HERMES_SKILLS_DIR = REPO_ROOT / "packages" / "hermes-skills" / "brandstack"
PLAYBOOKS_DIR = REPO_ROOT / "packages" / "prompts" / "steps"

# Mapping: command file slug → workflow step key
# Also includes steps that don't have command files (generated from prompts.py)
STEP_MAP = {
    "intake": "intake",
    "context-analysis": "context_analysis",
    "audience": "audience",
    "positioning": "positioning",
    "brand-story": "brand_story",
    "pillars": "pillars",
    "naming": "naming",
    "experience-blueprint": "experience_blueprint",
    "design-sensory-cues": "design_sensory_cues",
    "deck-outline": "deck_outline",
    "critique": "critique",
    "client-email": "client_email",
    "feedback-matrix": "client_review",
    "brand-opportunity": "brand_opportunity",
    "visual-identity-brief": "visual_identity_brief",
    "final-handover": "final_handover",
}

# Steps without command files (none today). Keys map to a one-line instruction.
EXTRA_STEPS: dict[str, str] = {}


def parse_command_md(filepath: Path) -> dict:
    """Parse a command .md file into structured fields."""
    text = filepath.read_text().strip()
    # Extract purpose
    purpose_match = re.search(r"## Purpose\s*\n\s*(.+?)(?=\n##|\Z)", text, re.DOTALL)
    purpose = purpose_match.group(1).strip() if purpose_match else ""
    # Extract process steps
    process_match = re.search(r"## Process\s*\n\s*(.+?)(?=\n##|\Z)", text, re.DOTALL)
    process = process_match.group(1).strip() if process_match else ""
    # Extract output format
    # Output Format is the last section and its fenced example contains "##"
    # headings, so it runs to the end of the file.
    output_match = re.search(r"## Output Format\s*\n(.+)\Z", text, re.DOTALL)
    output_format = output_match.group(1).strip() if output_match else ""
    # Extract quality bar
    quality_match = re.search(r"## Quality Bar\s*\n\s*(.+?)(?=\n##|\Z)", text, re.DOTALL)
    quality_bar = quality_match.group(1).strip() if quality_match else ""
    # Extract required inputs
    inputs_match = re.search(r"## Required Inputs\s*\n\s*(.+?)(?=\n##|\Z)", text, re.DOTALL)
    required_inputs = inputs_match.group(1).strip() if inputs_match else ""

    return {
        "title": filepath.stem,
        "purpose": purpose,
        "process": process,
        "output_format": output_format,
        "required_inputs": required_inputs,
        "quality_bar": quality_bar,
        "raw": text,
    }


def _sentence(text: str) -> str:
    text = text.strip().rstrip(".:;")
    return f"{text}." if text else ""


def generate_step_instruction(parsed: dict) -> str:
    """Generate a condensed one-line summary from parsed command data.

    Purpose plus the first numbered process step (skipping lead-in lines such
    as "For each value:"), each ending in exactly one period.
    """
    purpose = _sentence(parsed["purpose"])
    process_lines = [
        l.strip() for l in parsed["process"].split("\n")
        if re.match(r"^\d+\.", l.strip())
    ]
    first_process = re.sub(r"^\d+\.\s*", "", process_lines[0]) if process_lines else ""
    if first_process and len(purpose) < 90:
        return f"{purpose} {_sentence(first_process)}"
    return purpose


def generate_playbook(parsed: dict, step_key: str) -> str:
    """Generate the step playbook injected into the chat system prompt."""
    parts = [f"Purpose: {_sentence(parsed['purpose'])}"]
    if parsed["required_inputs"]:
        parts.append("Inputs to draw on (from the brief, saved outputs, and conversation):\n" + parsed["required_inputs"])
    if parsed["process"]:
        parts.append("Process:\n" + parsed["process"])
    if parsed["quality_bar"]:
        parts.append("Quality bar:\n" + parsed["quality_bar"])
    if parsed["output_format"]:
        parts.append(
            "Deliverable format (use when producing the full deliverable; for quick questions, "
            "answer directly and offer to produce it):\n" + parsed["output_format"]
        )
    header = f"<!-- GENERATED from packages/workflow-commands by scripts/generate_workflow_knowledge.py. Do not edit. -->\n"
    return header + "\n\n".join(parts) + "\n"


def generate_step_instructions() -> dict:
    """Generate the full STEP_INSTRUCTIONS dict from command files."""
    result = {}
    for slug, step_key in STEP_MAP.items():
        filepath = COMMANDS_DIR / f"{slug}.md"
        if filepath.exists():
            parsed = parse_command_md(filepath)
            result[step_key] = generate_step_instruction(parsed)
    # Add extra steps not in command files
    result.update(EXTRA_STEPS)
    return result


def generate_skill_md(parsed: dict, step_key: str) -> str:
    """Generate a Hermes SKILL.md file from parsed command data."""
    return f"""# Skill: {step_key.replace("_", " ").title()}

{parsed["raw"]}

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `{step_key}` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
"""


def write_step_instructions(instructions: dict) -> str:
    """Generate the Python code block for STEP_INSTRUCTIONS."""
    lines = ["STEP_INSTRUCTIONS = {"]
    for key in sorted(instructions.keys()):
        val = instructions[key].replace('"', '\\"')
        lines.append(f'    "{key}": "{val}",')
    lines.append("}")
    return "\n".join(lines)


def check_drift() -> bool:
    """Check if generated content matches existing files. Returns True if drift detected."""
    missing = [str(COMMANDS_DIR / f'{slug}.md') for slug in STEP_MAP if not (COMMANDS_DIR / f'{slug}.md').is_file()]
    if missing:
        print('DRIFT DETECTED: canonical command files are missing: ' + ', '.join(missing))
        return True
    instructions = generate_step_instructions()
    generated_block = write_step_instructions(instructions)

    existing = PROMPTS_PY.read_text()
    # Extract current STEP_INSTRUCTIONS block
    match = re.search(r"STEP_INSTRUCTIONS = \{[^}]+\}", existing)
    if not match:
        print("ERROR: Could not find STEP_INSTRUCTIONS in prompts.py")
        return True

    current = match.group(0)
    generated_clean = re.sub(r"\s+", " ", generated_block).strip()
    current_clean = re.sub(r"\s+", " ", current).strip()

    if current_clean != generated_clean:
        print("DRIFT DETECTED: STEP_INSTRUCTIONS in prompts.py does not match command files.")
        print("Run: python scripts/generate_workflow_knowledge.py")
        return True

    # Check Hermes skills
    for slug, step_key in STEP_MAP.items():
        filepath = COMMANDS_DIR / f"{slug}.md"
        skill_path = HERMES_SKILLS_DIR / f"{step_key}.md"
        expected = generate_skill_md(parse_command_md(filepath), step_key)
        if not skill_path.is_file():
            print(f"DRIFT DETECTED: {skill_path} is missing.")
            return True
        if skill_path.read_text().strip() != expected.strip():
            print(f"DRIFT DETECTED: {skill_path} does not match command file.")
            return True

    for slug, step_key in STEP_MAP.items():
        filepath = COMMANDS_DIR / f"{slug}.md"
        if not filepath.exists():
            continue
        playbook_path = PLAYBOOKS_DIR / f"{step_key}.md"
        expected = generate_playbook(parse_command_md(filepath), step_key)
        if not playbook_path.exists():
            print(f"DRIFT DETECTED: {playbook_path} is missing.")
            return True
        if playbook_path.read_text().strip() != expected.strip():
            print(f"DRIFT DETECTED: {playbook_path} does not match command file.")
            return True

    print("No drift detected. All generated content matches canonical source.")
    return False


def generate_all():
    """Generate all derived artifacts from command files."""
    missing = [slug for slug in STEP_MAP if not (COMMANDS_DIR / f'{slug}.md').is_file()]
    if missing:
        raise SystemExit('Cannot generate: canonical command files are missing: ' + ', '.join(missing))
    # 1. Generate STEP_INSTRUCTIONS and update prompts.py
    instructions = generate_step_instructions()
    generated_block = write_step_instructions(instructions)

    existing = PROMPTS_PY.read_text()
    updated = re.sub(
        r"STEP_INSTRUCTIONS = \{[^}]+\}",
        generated_block.replace("\\", "\\\\"),
        existing,
    )
    PROMPTS_PY.write_text(updated)
    print(f"Updated STEP_INSTRUCTIONS in {PROMPTS_PY}")

    # 2. Generate Hermes SKILL.md files
    HERMES_SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    for slug, step_key in STEP_MAP.items():
        filepath = COMMANDS_DIR / f"{slug}.md"
        if filepath.exists():
            parsed = parse_command_md(filepath)
            skill_content = generate_skill_md(parsed, step_key)
            skill_path = HERMES_SKILLS_DIR / f"{step_key}.md"
            skill_path.write_text(skill_content)
            print(f"Generated {skill_path}")

    # 3. Generate chat step playbooks
    PLAYBOOKS_DIR.mkdir(parents=True, exist_ok=True)
    for slug, step_key in STEP_MAP.items():
        filepath = COMMANDS_DIR / f"{slug}.md"
        if filepath.exists():
            playbook_path = PLAYBOOKS_DIR / f"{step_key}.md"
            playbook_path.write_text(generate_playbook(parse_command_md(filepath), step_key))
            print(f"Generated {playbook_path}")

    print(f"\nDone. Canonical source: {COMMANDS_DIR}")
    print(f"Generated {len(STEP_MAP)} step instructions, playbooks, and skill files.")


if __name__ == "__main__":
    if "--check" in sys.argv:
        drift = check_drift()
        sys.exit(1 if drift else 0)
    else:
        generate_all()
