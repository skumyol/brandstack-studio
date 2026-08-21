# Source-of-Truth Consolidation

## Problem

Workflow knowledge lived in three places:
1. `brandstack_back/commands/*.md` — 13 detailed command files (Purpose, Required Inputs, Process, Output Format)
2. `apps/api/app/services/prompts.py` — `STEP_INSTRUCTIONS` dict (condensed one-liners) + `AGENTS` dict
3. Future `packages/hermes-skills/` — SKILL.md files for Hermes (didn't exist yet)

Adding a third copy without consolidation would create drift risk.

## Decision

**Canonical source: `brandstack_back/commands/*.md`**

These files are the most detailed and complete, containing Purpose, Required Inputs, Process, and Output Format for each workflow step. All other representations are generated from them.

## Generator

`scripts/generate_workflow_knowledge.py` reads the command `.md` files and generates:

1. **`STEP_INSTRUCTIONS` in `prompts.py`** — Condensed one-liners derived from Purpose + first Process step
2. **`packages/hermes-skills/brandstack/*.md`** — Full SKILL.md files for Hermes, containing the complete command content plus integration notes

### Step Mapping

| Command File | Workflow Step Key |
|---|---|
| `intake.md` | `intake` |
| `context-analysis.md` | `context_analysis` |
| `audience.md` | `audience` |
| `positioning.md` | `positioning` |
| `brand-story.md` | `brand_story` |
| `pillars.md` | `pillars` |
| `naming.md` | `naming` |
| `experience-blueprint.md` | `experience_blueprint` |
| `design-sensory-cues.md` | `design_sensory_cues` |
| `deck-outline.md` | `deck_outline` |
| `critique.md` | `critique` |
| `client-email.md` | `client_email` |
| `feedback-matrix.md` | `client_review` |

### Steps without command files

Three steps don't have command files and remain hardcoded in the generator:
- `brand_opportunity` — identified during positioning, no standalone command
- `visual_identity_brief` — design brief step, no command file
- `final_handover` — compilation step, no command file

### Usage

```bash
# Generate all derived artifacts
python scripts/generate_workflow_knowledge.py

# Check for drift (CI)
python scripts/generate_workflow_knowledge.py --check
```

### CI Drift Check

Add to CI pipeline:
```yaml
- name: Check workflow knowledge drift
  run: python scripts/generate_workflow_knowledge.py --check
```

This ensures any changes to command `.md` files are propagated to `prompts.py` and Hermes skills.

## AGENTS dict

The `AGENTS` dict in `prompts.py` (brand_strategist, hospitality_specialist, etc.) is **not** generated from command files. These are persona definitions, not workflow step instructions. They remain hand-maintained in `prompts.py` as they encode agency style and role specialization, not step-by-step process knowledge.
