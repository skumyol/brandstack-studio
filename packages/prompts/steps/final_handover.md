<!-- GENERATED from packages/workflow-commands by scripts/generate_workflow_knowledge.py. Do not edit. -->
Purpose: Compile final deliverables, export files, and handover notes for the client and design team.

Inputs to draw on (from the brief, saved outputs, and conversation):
- Approved outputs
- Decision log
- Open items
- Design team and operator contacts

Process:
1. List every approved deliverable and its final version.
2. Summarise key decisions and their rationale.
3. List open items with owners and dates.
4. Write handover notes for the design team and operator.

Quality bar:
- Only list outputs that are approved; mark anything still in draft.
- Every open item has an owner and a date.
- Handover notes should let a new team member continue without a meeting.

Deliverable format (use when producing the full deliverable; for quick questions, answer directly and offer to produce it):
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
