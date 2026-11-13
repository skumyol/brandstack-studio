# Skill: Positioning

# Command: /positioning

## Purpose

Create a focused brand positioning based on project truth, market gap, and audience relevance.

## Required Inputs

- Project brief
- Context analysis
- Audience segments
- Client ambition
- Competitive set

## Process

1. Identify the project’s credible ownership territory.
2. Define what the brand should not claim.
3. Create 3 positioning routes.
4. Evaluate each route.
5. Recommend one route.

## Quality Bar

- A route that could be claimed by any competitor in the set is not a route — cut it.
- The differentiator must not be a table stake (e.g. "great service", "prime location", "quality").
- Every route needs proof points the project can actually deliver.
- Include 3–4 "this brand is not / will never" boundary statements for the recommended route.
- The audience in the statement must be specific enough to own, never "everyone who values quality".
- Be opinionated: recommend one route and say plainly why the others are weaker.

## Output Format

```markdown
# Brand Positioning

## 1. Positioning Challenge

## 2. Strategic Opportunity

## 3. Positioning Routes

### Route A: [Title]
- Core Idea:
- Why It Works:
- Risks:
- Best For:

### Route B: [Title]
...

### Route C: [Title]
...

## 4. Recommendation

## 5. Positioning Statement

[Project] is [category / role] for [audience], offering [distinctive value] through [proof points], so that [emotional / business outcome].

## 6. One-line Client Version
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `positioning` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
