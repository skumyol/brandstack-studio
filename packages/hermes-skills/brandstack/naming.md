# Skill: Naming

# Command: /naming

## Purpose

Develop naming routes, name options, rationales, and risk notes.

## Required Inputs

- Brand positioning
- Project type
- Language requirements
- Market
- Desired tone
- Naming constraints
- Names to avoid
- Existing parent brand / operator rules

## Process

1. Define naming criteria.
2. Create 4-6 naming territories.
3. Generate options under each route.
4. Shortlist strongest names.
5. Provide rationale and risk notes.
6. If bilingual, explain Chinese-English alignment.

## Output Format

```markdown
# Naming Strategy

## 1. Naming Criteria

## 2. Naming Territories

### Route 1: [Title]
- Logic:
- Tone:
- Name Options:
- Risks:

## 3. Recommended Shortlist

| Name | Route | Meaning | Strength | Risk |
|---|---|---|---|---|

## 4. Final Recommendation

## 5. Rationale
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `naming` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
