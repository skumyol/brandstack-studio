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

## Output Format

```markdown
# Target Audience

## Segment 1: [Name]

### Profile
### Motivation
### What They Seek
### What They Avoid
### What This Project Means to Them

## Segment 2: [Name]

...

## Audience Implications for Brand Strategy
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `audience` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
