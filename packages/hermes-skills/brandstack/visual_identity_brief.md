# Skill: Visual Identity Brief

# Command: /visual-identity-brief

## Purpose

Define the visual identity direction: typography, color, imagery, grid, and layout principles.

## Required Inputs

- Positioning
- Brand pillars
- Design / sensory cues
- Audience
- Category visual codes
- Application priorities

## Process

1. Write an identity strategy statement that links visuals to positioning.
2. Define logo direction and what to avoid.
3. Specify color, typography, imagery, and layout principles.
4. List priority applications for the design team.

## Quality Bar

- Write for a designer who has never seen the brand.
- "Clean and modern" means nothing; specify weight, contrast, spacing, finish, and reference real typefaces, colors (with HEX where useful), and precedents.
- Give the palette proportions: one dominant color, one secondary, one accent. Start from roughly 60/30/10 and say where the brand departs from it.
- Check text and background pairs against WCAG AA: 4.5:1 for body text, 3:1 for large text and UI elements. Mark any pair that fails and say where it is still usable (for example, decorative use only).
- Note category visual clichés to break, not just directions to follow.
- Every direction should be actionable, not aspirational.

## Output Format

```markdown
# Visual Identity Brief

## 1. Identity Strategy Statement

## 2. Logo Direction

## 3. Color Palette

| Role | Color | Share | Contrast on paper / ink | Rationale |
|---|---|---|---|---|

## 4. Typography

## 5. Imagery & Photography

## 6. Layout & Grid Principles

## 7. Category Clichés to Avoid

## 8. Priority Applications
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `visual_identity_brief` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
