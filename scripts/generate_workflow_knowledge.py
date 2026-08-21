#!/usr/bin/env python3
"""
Source-of-truth generator: reads canonical command .md files and generates
derived artifacts (STEP_INSTRUCTIONS for prompts.py, SKILL.md for Hermes).

Canonical source: brandstack_back/commands/*.md
Generated outputs:
  1. apps/api/app/services/prompts.py — STEP_INSTRUCTIONS dict (condensed)
  2. packages/hermes-skills/brandstack/*.md — SKILL.md files (full command content)

Usage:
  python scripts/generate_workflow_knowledge.py          # generate both
  python scripts/generate_workflow_knowledge.py --check   # check for drift
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
COMMANDS_DIR = REPO_ROOT.parent / "brandstack_back" / "commands"
PROMPTS_PY = REPO_ROOT / "apps" / "api" / "app" / "services" / "prompts.py"
HERMES_SKILLS_DIR = REPO_ROOT / "packages" / "hermes-skills" / "brandstack"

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
}

# Steps without command files — keep their existing prompts.py instructions
EXTRA_STEPS = {
    "brand_opportunity": "Identify the strategic tension and define the brand opportunity that the project can uniquely own.",
    "visual_identity_brief": "Define the visual identity direction: typography, color, imagery, grid, and layout principles.",
    "final_handover": "Compile final deliverables, export files, and handover notes for the client and design team.",
}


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
    output_match = re.search(r"## Output Format\s*\n(.+?)(?=\n##|\Z)", text, re.DOTALL)
    output_format = output_match.group(1).strip() if output_match else ""
    # Extract required inputs
    inputs_match = re.search(r"## Required Inputs\s*\n\s*(.+?)(?=\n##|\Z)", text, re.DOTALL)
    required_inputs = inputs_match.group(1).strip() if inputs_match else ""

    return {
        "title": filepath.stem,
        "purpose": purpose,
        "process": process,
        "output_format": output_format,
        "required_inputs": required_inputs,
        "raw": text,
    }


def generate_step_instruction(parsed: dict) -> str:
    """Generate a condensed one-liner from parsed command data."""
    purpose = parsed["purpose"]
    # Take first process step for additional context
    process_lines = [l.strip() for l in parsed["process"].split("\n") if l.strip()]
    first_process = process_lines[0].lstrip("0123456789. ") if process_lines else ""
    if first_process and len(purpose) < 80:
        return f"{purpose} {first_process}."
    return purpose.rstrip(".") + "."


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
    if HERMES_SKILLS_DIR.exists():
        for slug, step_key in STEP_MAP.items():
            filepath = COMMANDS_DIR / f"{slug}.md"
            skill_path = HERMES_SKILLS_DIR / f"{step_key}.md"
            if filepath.exists():
                parsed = parse_command_md(filepath)
                expected = generate_skill_md(parsed, step_key)
                if skill_path.exists():
                    actual = skill_path.read_text()
                    if actual.strip() != expected.strip():
                        print(f"DRIFT DETECTED: {skill_path} does not match command file.")
                        return True
                else:
                    print(f"DRIFT DETECTED: {skill_path} is missing.")
                    return True

    print("No drift detected. All generated content matches canonical source.")
    return False


def generate_all():
    """Generate all derived artifacts from command files."""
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

    print(f"\nDone. Canonical source: {COMMANDS_DIR}")
    print(f"Generated {len(STEP_MAP)} step instructions + {len(STEP_MAP)} skill files.")


if __name__ == "__main__":
    if "--check" in sys.argv:
        drift = check_drift()
        sys.exit(1 if drift else 0)
    else:
        generate_all()
