# Skill: Critique

# Command: /critique

## Purpose

Review brand strategy, copy, naming, experience, or deck logic with a critical eye.

## Required Inputs

- Content to review
- Project context
- Intended audience
- Desired output type

## Process

1. Identify the strongest part.
2. Identify strategic weaknesses.
3. Check whether claims are supported.
4. Flag generic or inflated language.
5. Check cultural and operational credibility.
6. Recommend revision direction.

## Output Format

```markdown
# Critique Report

## 1. Overall Assessment

## 2. What Works

## 3. Strategic Logic Issues

## 4. Tone / Language Issues

## 5. Cultural / Contextual Issues

## 6. Operational / Commercial Issues

## 7. Client-facing Risks

## 8. Recommended Revision Direction

## 9. Suggested Rewrite, if useful
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `critique` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
