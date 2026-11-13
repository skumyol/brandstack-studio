# Skill: Deck Outline

# Command: /deck-outline

## Purpose

Create a client-ready presentation structure.

## Required Inputs

- Project stage
- Available content
- Audience
- Desired decision
- Time available for presentation

## Process

1. Define the presentation objective.
2. Create slide-by-slide logic.
3. Keep one key message per slide.
4. Suggest visual direction where helpful.
5. Mark slides that require client decision.

## Quality Bar

- One key message per slide, written as a full sentence, not a topic label.
- The story should build to the decision you need from the client; mark decision slides.
- Front-load the recommendation; avoid long context sections before the point.
- Suggest a visual for every slide that carries an argument.

## Output Format

```markdown
# Deck Outline

## Presentation Objective

## Recommended Structure

| Page | Title | Key Message | Suggested Visual | Decision Needed |
|---|---|---|---|---|

## Opening Script

## Key Risks / Questions to Prepare For
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `deck_outline` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
