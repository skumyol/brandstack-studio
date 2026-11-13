# Skill: Audience

# Command: /audience

## Purpose

Create useful target audience segments for branding work.

## Required Inputs

- Project type
- Location
- Price / market level
- Product components
- Client ambition
- Known audience data

## Process

1. Avoid generic demographic-only personas.
2. Define audience by motivation, lifestyle, cultural attitude, and decision trigger.
3. Make each persona useful for brand positioning and experience design.
4. Include what the project means to them.

## Quality Bar

- Define segments by motivation, decision trigger, and the job they hire the project to do — demographics are supporting detail only.
- Capture audience language: the words they would use for their problem and their ideal outcome.
- State who the project is not for, and why; this sharpens positioning.
- 2–4 segments is usually right; rank them (primary first) and say why.
- Each segment must imply something concrete for positioning, messaging, and experience.

## Output Format

```markdown
# Target Audience

## Segment 1: [Name]

### Profile
### Motivation
### What They Seek
### What They Avoid
### What This Project Means to Them
### Decision Trigger
### Their Language
Words and phrases this segment actually uses (and words that would put them off), in their own register. Mark each as observed (from research, reviews, interviews) or assumed.

## Segment 2: [Name]

...

## Audience Language Bank

| Segment | Words they use | Words to avoid | Source (observed / assumed) |
|---|---|---|---|

## Audience Implications for Brand Strategy
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `audience` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
