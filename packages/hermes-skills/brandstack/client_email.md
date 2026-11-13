# Skill: Client Email

# Command: /client-email

## Purpose

Draft clear, diplomatic client emails for branding projects.

## Required Inputs

- Email purpose
- Recipient
- Context
- Key message
- Attachments / links
- Required action
- Tone

## Process

1. Clarify the desired outcome.
2. Keep the email concise.
3. Make action items clear.
4. Use professional but natural language.

## Quality Bar

- Lead with the purpose and the action needed; context comes second.
- One email, one main ask; put deadlines and owners in plain sight.
- Diplomatic but direct: no hedging chains or over-apology.
- Keep under 200 words unless the brief requires more.

## Output Format

```markdown
Subject: [Subject]

Hi [Name],

[Email body]

Best,
[Name]
```

## Hermes Integration Notes

- This skill is invoked when the Hermes agent handles the `client_email` workflow step.
- BrandStack RAG context (project brief, chat history, saved outputs) is injected into the prompt alongside HERMES_HOME memory.
- The output format above should be followed when generating deliverables for this step.
