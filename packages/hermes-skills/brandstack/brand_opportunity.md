# Skill: Brand Opportunity

# Command: /brand-opportunity

## Purpose

Identify the strategic tension and define the brand opportunity that the project can uniquely own.

## Required Inputs

- Project brief
- Context analysis
- Audience segments
- Competitive set

## Process

1. State the core tension between what the audience wants and what the market offers.
2. Identify the white space competitors leave open.
3. Test the opportunity against project truths: can this project credibly own it?
4. Define the opportunity in one sentence and outline what it unlocks.

## Quality Bar

- The opportunity must be specific to this project; if a competitor could claim it, sharpen it.
- Ground it in at least two concrete project truths (site, product, people, heritage, operator).
- Distinguish a real gap from a gap that exists because there is no demand.
- Name what the brand would have to give up to own this space.

## Output Format

```markdown
# Brand Opportunity

## 1. The Tension

## 2. Market White Space

## 3. Why This Project Can Own It

| Project Truth | How It Supports the Opportunity |
|---|---|

## 4. The Opportunity in One Sentence

## 5. What It Unlocks / What It Costs
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `brand_opportunity` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
