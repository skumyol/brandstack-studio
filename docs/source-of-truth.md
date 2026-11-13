# Source-of-Truth Consolidation

## Problem

Workflow knowledge lived in three places:
1. `brandstack_back/commands/*.md` — detailed command files (Purpose, Required Inputs, Process, Quality Bar, Output Format)
2. `apps/api/app/services/prompts.py` — `STEP_INSTRUCTIONS` dict (condensed one-liners) + `AGENTS` dict
3. Future `packages/hermes-skills/` — SKILL.md files for Hermes (didn't exist yet)

Adding a third copy without consolidation would create drift risk.

## Decision

**Canonical source: `packages/workflow-commands/*.md`**

The command files are now versioned in this repository. They were imported
from the sibling `brandstack_back/commands` directory so a clean checkout and
CI can reproduce the generated knowledge without another repository.

These files are the most detailed and complete, containing Purpose, Required Inputs, Process, and Output Format for each workflow step. All other representations are generated from them.

## Generator

`scripts/generate_workflow_knowledge.py` reads the command `.md` files and generates:

1. **`STEP_INSTRUCTIONS` in `prompts.py`** — One-line summaries (Purpose + first numbered Process step). Used for UI step guidance and step summaries, not as the chat instruction.
2. **`packages/prompts/steps/*.md`** — Step playbooks (purpose, inputs, process, quality bar, deliverable format). `build_chat_prompt` injects the active step's playbook into the system prompt, via `load_step_playbook()`.
3. **`packages/hermes-skills/brandstack/*.md`** — Full SKILL.md files for Hermes, containing the complete command content plus integration notes

### Chat system prompt layers

`build_chat_prompt` assembles, most general first:

1. `packages/prompts/brandstack-master.md` — principles, house style, banned language, response behaviour (hand-maintained)
2. `AGENTS[agent]` — persona (hand-maintained)
3. Step playbook — generated, see above
4. The user's active prompt override for the step (Settings → AI → Prompt overrides, `PromptTemplate.key == step`), which takes precedence over the playbook
5. Project context from `context_retrieval` (brief, saved outputs, decisions, feedback, sources)

### Quality bars and credits

The `## Quality Bar` sections in the command files are partly adapted from
[arnabbagxd/Brand-building-skills](https://github.com/arnabbagxd/Brand-building-skills)
(MIT licence): positioning red flags and "refuses to be" boundaries, audience language and
"not for" segments, the seven naming tests and naming anti-patterns, brand-story principles,
and visual-identity specificity rules. They were rewritten for BrandStack's agency and
hospitality context rather than copied.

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
| `brand-opportunity.md` | `brand_opportunity` |
| `visual-identity-brief.md` | `visual_identity_brief` |
| `final-handover.md` | `final_handover` |

Every workflow step now has a command file. `EXTRA_STEPS` in the generator remains for
any future step that needs a hardcoded one-liner.

### Usage

```bash
# Generate all derived artifacts
python scripts/generate_workflow_knowledge.py

# Check for drift (CI)
python scripts/generate_workflow_knowledge.py --check
```

### CI Drift Check

`.github/workflows/skill-drift-check.yml` runs `--check`, which ensures command file changes are
propagated to `prompts.py`, the step playbooks, and the Hermes skills.

## AGENTS dict

The `AGENTS` dict in `prompts.py` (brand_strategist, hospitality_specialist, etc.) is **not** generated from command files. These are persona definitions, not workflow step instructions. They remain hand-maintained in `prompts.py` as they encode agency style and role specialization, not step-by-step process knowledge.
