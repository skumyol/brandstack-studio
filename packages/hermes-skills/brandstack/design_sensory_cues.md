# Skill: Design Sensory Cues

# Command: /design-sensory-cues

## Purpose

Turn brand values or pillars into design and sensory cues.

## Required Inputs

- Brand values / pillars
- Project type
- Spaces
- Material direction
- Service tone
- Audience

## Process

For each value:
1. Identify the emotional intent.
2. Translate into visual, material, sound, scent, light, spatial, and service cues.
3. Keep cues specific and implementable.
4. Limit to 4-6 cues per value unless requested.

## Quality Bar

- Cues must be specific enough to brief a designer: material, finish, colour family, light temperature, sound level, scent note.
- Avoid adjectives that mean nothing on their own ("clean", "modern", "luxurious").
- Reference real materials, typefaces, or precedents where helpful.
- Check that cues work together across values; flag conflicts.

## Output Format

```markdown
# Design / Sensory Cues

| Value / Pillar | Design / Sensory Cues |
|---|---|
| [Value] | 1. ...<br>2. ...<br>3. ...<br>4. ... |
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `design_sensory_cues` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
