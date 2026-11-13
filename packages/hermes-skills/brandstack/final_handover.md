# Skill: Final Handover

# Command: /final-handover

## Purpose

Compile final deliverables, export files, and handover notes for the client and design team.

## Required Inputs

- Approved outputs
- Decision log
- Open items
- Design team and operator contacts

## Process

1. List every approved deliverable and its final version.
2. Summarise key decisions and their rationale.
3. List open items with owners and dates.
4. Write handover notes for the design team and operator.

## Quality Bar

- Only list outputs that are approved; mark anything still in draft.
- Every open item has an owner and a date.
- Handover notes should let a new team member continue without a meeting.

## Output Format

```markdown
# Final Handover

## 1. Deliverables

| Deliverable | Version | Status | Notes |
|---|---|---|---|

## 2. Key Decisions

## 3. Open Items

| Item | Owner | Due |
|---|---|---|

## 4. Notes for the Design Team

## 5. Notes for the Operator / Client
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `final_handover` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
