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

## Quality Bar

- Apply the seven tests silently to every name: sound, memory, spelling, story, logo, expansion, trust. Surface the ones that change a recommendation.
- No random AI-sounding coinages (Nexa, Velora, Lumio) or lazy suffixes (-ly, -ify, -io, -hub) without a strategic reason.
- Be honest about weak names: say plainly "too generic", "hard to own", "pronunciation problem".
- Flag obvious conflicts and negative meanings in the target languages, but never claim trademark or domain availability — recommend formal checks.
- Bilingual names: explain sound and meaning alignment in both languages.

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
