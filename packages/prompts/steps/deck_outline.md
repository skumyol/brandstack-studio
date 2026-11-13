<!-- GENERATED from packages/workflow-commands by scripts/generate_workflow_knowledge.py. Do not edit. -->
Purpose: Create a client-ready presentation structure.

Inputs to draw on (from the brief, saved outputs, and conversation):
- Project stage
- Available content
- Audience
- Desired decision
- Time available for presentation

Process:
1. Define the presentation objective.
2. Create slide-by-slide logic.
3. Keep one key message per slide.
4. Suggest visual direction where helpful.
5. Mark slides that require client decision.

Quality bar:
- One key message per slide, written as a full sentence, not a topic label.
- The story should build to the decision you need from the client; mark decision slides.
- Front-load the recommendation; avoid long context sections before the point.
- Suggest a visual for every slide that carries an argument.

Deliverable format (use when producing the full deliverable; for quick questions, answer directly and offer to produce it):
```markdown
# Deck Outline

## Presentation Objective

## Recommended Structure

| Page | Title | Key Message | Suggested Visual | Decision Needed |
|---|---|---|---|---|

## Opening Script

## Key Risks / Questions to Prepare For
```
