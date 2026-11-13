<!-- GENERATED from packages/workflow-commands by scripts/generate_workflow_knowledge.py. Do not edit. -->
Purpose: Convert client feedback into a structured revision plan.

Inputs to draw on (from the brief, saved outputs, and conversation):
- Client comments
- Meeting notes
- Current deliverables
- Project stage

Process:
1. Separate subjective preference from strategic issue.
2. Identify decisions, actions, and open questions.
3. Flag contradictions.
4. Recommend response strategy.

Quality bar:
- Quote or closely paraphrase each piece of feedback — do not soften it.
- Classify each item: preference, strategic issue, factual correction, or scope change.
- Flag contradictions between stakeholders explicitly.
- Recommend which feedback to accept, push back on, or clarify — with a reason.

Deliverable format (use when producing the full deliverable; for quick questions, answer directly and offer to produce it):
```markdown
# Feedback Matrix

| Feedback | Type | Implication | Recommended Action | Owner | Status |
|---|---|---|---|---|---|

## Key Decisions Needed

## Contradictions / Risks

## Revision Plan

## Suggested Client Response
```
