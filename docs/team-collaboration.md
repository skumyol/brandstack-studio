# Team & Collaboration

## Organizations

Organizations group users and projects together with role-based access control.

### Roles

| Role | Permissions |
|------|-------------|
| owner | Full org management, delete org, manage members |
| admin | Manage members, create/edit projects, style profiles, templates |
| member | Create/edit projects, view all org projects |
| viewer | View org projects only |

### Endpoints

- `POST /organizations` — Create org
- `GET /organizations` — List user's orgs
- `GET/PUT/DELETE /organizations/{id}` — CRUD
- `POST /organizations/{id}/members` — Add member
- `DELETE /organizations/{id}/members/{user_id}` — Remove member
- `PATCH /organizations/{id}/members/{user_id}` — Update role

### Project Access

Projects can be personal (owner_id only) or org-based (org_id set). Org projects are visible to all org members based on their role. The `ensure_owner()` function in `projects.py` checks both direct ownership and org membership.

## Style Profiles

Per-organization visual style settings used in deck exports.

- **Font**: Default "Georgia"
- **Accent color**: Default "#1a1a1a"
- **Grid**: Default "12-column"
- **Margin**: Default 48px

### Endpoints

- `GET /style-profiles` — List org's style profiles
- `POST /style-profiles` — Create
- `PUT/DELETE /style-profiles/{id}` — Update/Delete

Style profiles are referenced by `Project.style_profile_id` and applied during PPTX, IDJS, and IDML exports.

## Project Templates

Reusable workflow step and brief templates for creating new projects with predefined configurations.

- **Workflow steps**: JSON array of step definitions
- **Brief template**: JSON object with brief fields

### Endpoints

- `GET /templates` — List templates (org-specific + global)
- `POST /templates` — Create
- `PUT/DELETE /templates/{id}` — Update/Delete

## Approval Workflow

Outputs go through a structured approval process:

```text
Draft → Submitted → Reviewed → Approved/Rejected
```

### States

- **draft** — Initial state, author is still editing
- **submitted** — Author submits for review
- **reviewed** — Reviewer has reviewed
- **approved** — Approved by reviewer
- **rejected** — Rejected by reviewer with comments

### Approval Records

Each state transition creates an `ApprovalRecord`:
- `user_id` — Who performed the action
- `action` — submitted, reviewed, approved, rejected
- `comment` — Optional comment
- `created_at` — Timestamp

### Endpoints

- `POST /outputs/{id}/submit` — Submit for review
- `POST /outputs/{id}/approve` — Approve
- `POST /outputs/{id}/reject` — Reject with comment

## Client Access

Token-based external sharing for stakeholders who don't have BrandStack accounts.

### How It Works

1. Project owner generates a client access link via `POST /client-access`
2. A unique token is created and stored in `ClientAccess` record
3. Client accesses via `/client/{token}` — no login required
4. Client can view outputs and (if commenter role) submit feedback

### Roles

- **viewer** — Read-only access to reviewed/approved outputs
- **commenter** — Can submit feedback on individual outputs or general feedback

### Features

- Links can have expiration dates
- Feedback stored as `FeedbackItem` records linked to the project
- Feedback includes stakeholder name, text, severity (normal/urgent), and status (open/resolved)

### Endpoints

- `POST /client-access` — Create access link
- `GET /client-access/{project_id}` — List links for a project
- `DELETE /client-access/{id}` — Revoke access
- `GET /client/{token}` — Public endpoint for client view
- `POST /client/{token}/feedback` — Submit feedback
