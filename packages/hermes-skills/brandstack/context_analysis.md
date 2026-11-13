# Skill: Context Analysis

# Command: /context-analysis

## Purpose

Translate site, market, culture, and competitive context into strategic implications.

## Required Inputs

- Project brief
- Location information
- Competitive references
- Audience information
- Site strengths and weaknesses
- Cultural or historical context

## Process

1. Separate facts from interpretations.
2. Identify what is distinctive, usable, and credible.
3. Avoid generic context description.
4. Turn observations into brand implications.

## Quality Bar

- Every observation must end in a "so what" for the brand; description without implication is filler.
- Profile the competitive set by what each competitor actually owns in the customer's mind, not by its amenities.
- Note where the category looks and sounds the same — shared clichés are differentiation opportunities.
- Mark facts that need verification; never invent market data, visitor numbers, or rankings.
- Close with the one opportunity the context makes credible for this project and no other.

## Output Format

```markdown
# Context Analysis

## 1. Context Snapshot

## 2. Location Logic

## 3. Market / Competitive Landscape

## 4. Audience Tension

## 5. Cultural / Local Relevance

## 6. Strategic Implications

| Observation | Why It Matters | Branding Implication |
|---|---|---|

## 7. Brand Opportunity
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `context_analysis` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
