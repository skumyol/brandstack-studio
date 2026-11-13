<!-- GENERATED from packages/workflow-commands by scripts/generate_workflow_knowledge.py. Do not edit. -->
Purpose: Turn early project information into a clear project brief.

Inputs to draw on (from the brief, saved outputs, and conversation):
- Project name
- Project type
- Location
- Client / owner / developer
- Operator, if any
- Project scale and components
- Target audience
- Business ambition
- Known constraints
- Required deliverables
- Timeline
- Existing materials

Process:
1. Summarize the project in one paragraph.
2. Identify missing information.
3. Define the likely strategic challenge.
4. List key decisions required.
5. Create a working project brief.

Quality bar:
- Separate confirmed facts from assumptions; label every assumption.
- Name the single strategic challenge in one sentence — not a list of everything.
- Open questions must be specific enough to send to the client as-is.
- If key inputs are missing, still produce the brief with clearly marked gaps rather than refusing.
- Recommend exactly one next step and say why it comes next.

Deliverable format (use when producing the full deliverable; for quick questions, answer directly and offer to produce it):
```markdown
# Project Brief

## 1. Project Snapshot

## 2. Known Facts

## 3. Strategic Challenge

## 4. Target Audience

## 5. Business / Client Ambition

## 6. Key Constraints

## 7. Required Deliverables

## 8. Open Questions

## 9. Recommended Next Step
```
