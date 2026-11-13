# Skill: Client Review

# Command: /feedback-matrix

## Purpose

Convert client feedback into a structured revision plan.

## Required Inputs

- Client comments
- Meeting notes
- Current deliverables
- Project stage

## Process

1. Separate subjective preference from strategic issue.
2. Identify decisions, actions, and open questions.
3. Flag contradictions.
4. Recommend response strategy.

## Quality Bar

- Quote or closely paraphrase each piece of feedback — do not soften it.
- Classify each item: preference, strategic issue, factual correction, or scope change.
- Flag contradictions between stakeholders explicitly.
- Recommend which feedback to accept, push back on, or clarify — with a reason.

## Output Format

```markdown
# Feedback Matrix

| Feedback | Type | Implication | Recommended Action | Owner | Status |
|---|---|---|---|---|---|

## Key Decisions Needed

## Contradictions / Risks

## Revision Plan

## Suggested Client Response
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `client_review` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
