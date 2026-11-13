# Skill: Brand Story

# Command: /brand-story

## Purpose

Write a brand story that is strategic, evocative, and grounded.

## Required Inputs

- Positioning
- Project context
- Audience
- Brand personality
- Desired tone
- Words / clichés to avoid

## Process

1. Identify the central narrative tension.
2. Define the story arc.
3. Write one concise version.
4. Write one more elevated version if useful.
5. Explain why the story supports the positioning.

## Quality Bar

- Specificity wins: concrete place, material, ritual, or person beats "a gap in the market".
- Name the tension or "villain" the brand stands against (sameness, excess, inauthenticity…).
- The guest/customer is the hero; the brand is the guide.
- Never open with a founding year or a superlative.
- Earned confidence, not claimed greatness — every claim should be traceable to a project truth.
- Read it aloud: if a sentence could appear on a competitor's website, rewrite it.

## Output Format

```markdown
# Brand Story

## 1. Narrative Logic

## 2. Core Story

[150-250 words]

## 3. Short Version

[50-80 words]

## 4. Tagline / Thought Starters

## 5. Why This Works
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `brand_story` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
