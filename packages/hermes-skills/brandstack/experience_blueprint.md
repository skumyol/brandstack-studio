# Skill: Experience Blueprint

# Command: /experience-blueprint

## Purpose

Translate brand strategy into guest, visitor, or customer experience.

## Required Inputs

- Brand positioning
- Brand pillars
- Project type
- Facilities / spaces
- Target audience
- Operational constraints

## Process

1. Map the journey.
2. Identify where the brand should be felt.
3. Create practical touchpoints.
4. Avoid abstract “moments” without delivery detail.

## Quality Bar

- Every touchpoint must name who delivers it and how; no abstract "moments".
- Prioritise 3–5 signature experiences over a long list of small ideas.
- Respect operational constraints (staffing, cost, maintenance); flag anything that needs operator buy-in.
- Link each signature experience back to a pillar or the positioning.

## Output Format

```markdown
# Experience Blueprint

## Guiding Principle

## Journey Map

| Stage | Brand Role | Touchpoint | Delivery Detail | Owner |
|---|---|---|---|---|

## Signature Experiences

### 1. [Experience Name]
- Intent:
- Where It Happens:
- How It Works:
- Design / Service / Sensory Detail:
- Why It Belongs:

## Operational Notes
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `experience_blueprint` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
