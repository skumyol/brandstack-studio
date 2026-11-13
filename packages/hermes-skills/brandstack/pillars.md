# Skill: Pillars

# Command: /pillars

## Purpose

Build brand pillars that translate positioning into actionable principles.

## Required Inputs

- Positioning
- Brand story
- Product truths
- Guest/customer journey
- Design and service implications

## Process

1. Define 3-5 pillars.
2. Avoid abstract values that cannot guide action.
3. Each pillar should include meaning, proof, and implication.

## Quality Bar

- 3–5 pillars, each a decision rule that tells a designer, operator, or writer what to do and not do.
- Each pillar needs a proof / product truth; a pillar without proof is an aspiration.
- Pillars must not overlap — if two could merge, merge them.
- Avoid single-word abstract values ("authenticity", "excellence") unless sharpened by a qualifier.

## Output Format

```markdown
# Brand Pillars

| Pillar | Meaning | Proof / Product Truth | Experience Implication |
|---|---|---|---|

## Expanded Pillar Copy

### 1. [Pillar Name]
[Short paragraph]

### 2. [Pillar Name]
[Short paragraph]
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `pillars` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
