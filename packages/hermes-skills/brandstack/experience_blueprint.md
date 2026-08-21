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
