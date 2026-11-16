# BrandStack Studio — Project Manager README

Practical guide for project managers, studio leads, and delivery coordinators. Last reviewed against the working application: **14 November 2026**.

BrandStack keeps a branding project's brief, research, AI conversations, saved strategy, reviews, and deliverables together. Your job is to keep the scope clear, assign the work, check the quality, coordinate decisions, and hand over the correct material. AI assists with drafting and critique; the studio remains responsible for the work it submits.

This guide describes current application behavior. Check the [release checklist](docs/release-checklist.md) and the evidence for your delivery version before making a production or client-delivery commitment.

## Contents

- [Start here](#start-here)
- [Responsibilities and access](#responsibilities-and-access)
- [Where work lives](#where-work-lives)
- [Run a project](#run-a-project)
- [Review, approval, and sharing](#review-approval-and-sharing)
- [Daily and weekly routine](#daily-and-weekly-routine)
- [Delivery and release readiness](#delivery-and-release-readiness)
- [Current limits and troubleshooting](#current-limits-and-troubleshooting)
- [Documentation map](#documentation-map)

## Start here

1. **Get the right address and account.** Ask the application owner for the studio URL and confirm that you can sign in. The development address is [localhost:4567](http://localhost:4567); it works on the machine running the app. Remote teammates and clients need a reachable environment URL.
2. **Confirm the organization and team.** In **Settings**, select or create the studio organization. Add existing registered accounts to the team and give them the access they need. Create shared client projects in the organization so the team can reach them.
3. **Check AI connections.** Confirm a provider is configured in Settings. **Preview mode** produces labeled example responses; it is useful for a demonstration, but does not establish that a paid AI provider is working.
4. **Create a project.** Open **Projects → New project**, enter the name, choose hotel, retail, or place, and select the organization and an available template if appropriate.
5. **Set the first working brief.** Add the client context, intended audience, business problem, scope, constraints, and required deliverables. Upload supporting material in **Sources**. Agree the initial workflow, owners, and due dates before drafting.

You do not need to install the software to manage projects in an available environment. Engineers can use the [developer setup instructions](README.md#local-setup). The seeded demo login in that document is for the local demonstration environment.

## Responsibilities and access

“Project manager” is a business responsibility, not a separate application permission. A member can manage project work; an admin or owner is needed for team administration. Owner-level actions remain reserved for owners.

| Person | Responsibility |
| --- | --- |
| Project manager | Scope, step assignments, dates, follow-up, review coordination, delivery checklist, and escalation |
| Strategy lead / author | Research, strategic reasoning, drafting, revisions, and saving outputs |
| Studio reviewer | Content quality, consistency, readiness for client review, and recorded studio decisions |
| Designer / production lead | Brand application, presentation quality, export inspection, and editable-file handover |
| Engineer / application owner | Environment access, provider configuration support, technical fixes, backups, deployment, and recovery |
| Client decision-maker | Feedback and decisions on the work shared through their review link |

Actual studio access is controlled by these roles:

| Application role | Practical access |
| --- | --- |
| Owner | Project editing and studio administration, including owner-level membership controls |
| Admin | Project editing and permitted team/studio administration |
| Member | Create and edit organization project work; no general team-administration access |
| Viewer | Read organization project work through the read-only workspace |

Personal projects are private to their owner. Organization projects are available to organization members according to their role. Step ownership is an assignment within a project; it does not grant access to someone outside the permitted team.

Client links have separate permissions: **View only** or **Review, comment & approve**. Clients do not need studio accounts to use a valid link.

## Where work lives

| Area | What to use it for |
| --- | --- |
| **Projects** | Find a project by name, client, or market; filter by type; sort by activity, progress, or name |
| **My work** | Review assigned steps, overdue/upcoming work, and open client feedback across accessible projects |
| **Overview** | Check studio activity totals; use these as context rather than a quality or approval score |
| **Workflow** | Choose the step, set its owner and due date in **Step details**, and add/reorder/remove steps when needed |
| **Work** | Use **Chat** for the selected step and **Brainstorm** for exploration; save the useful results |
| **Brief** | Maintain the project's working brief and inspect or restore saved versions |
| **Sources** | Keep research and reference materials with the project |
| **Outputs** | Read and edit saved documents; inspect versions, comments, critiques, client feedback, and decisions; export work |
| **Share review** | Manage client review links, permissions, expiry, and revocation |
| **Preview deck / Present live** | Prepare a deck, rehearse, and manage a live presentation when needed |
| **Settings** | Manage studio identity, AI connections, prompts, team access, templates, and deck styles |

**My work** appears when relevant work is available and its feed loads successfully. Its absence alone does not prove there are no open tasks; check the project workflow and feedback directly when coordinating a delivery.

A **conversation** is a working discussion. An **output** is saved project content with versions and review actions. A **workflow step** tracks activity; completing it is separate from approving a deliverable. A **template** supplies a starting structure, while a **deck style** controls document/export presentation.

## Run a project

Use the following checkpoints as a recommended management process. They are not additional approval gates automatically enforced by the application.

| Phase | PM actions | Evidence before moving on |
| --- | --- | --- |
| 1. Intake | Agree the problem, audience, stakeholders, scope, deliverables, and decision-maker | A usable brief, source material, and an agreed scope |
| 2. Plan | Choose the project template; adjust the steps; set owners and dates | A workflow the team understands, with immediate responsibilities assigned |
| 3. Develop | Coordinate context analysis, audience, positioning, story, naming, and relevant experience/identity work | Saved outputs tied to the intended work, with assumptions and gaps visible |
| 4. Studio review | Arrange a human review; use AI critique where helpful; request revisions | Work judged suitable for the client and deliberately submitted for review |
| 5. Client review | Check visibility; send the appropriate link; monitor comments and signed decisions | Feedback followed up and the client's decision recorded |
| 6. Handover | Inspect exported files; confirm versions, formats, recipients, and remaining actions | Reviewed deliverables and an explicit handover record |

Workflow templates differ by project type and can be customized. A hotel project starts with a 16-step workflow; do not assume every project has the same steps or that a percentage-complete indicator means the work is approved.

To assign a step, open **Workflow**, select it, and expand **Step details** to set **Owner** and **Due**. Use **Edit workflow** to manage the sequence or **Add step** to extend it. Changes save automatically. On smaller screens, the workflow opens separately; **Open step workspace** returns to the selected work.

When the team completes a step, inspect the saved work and any automatic summary. Automatic summaries remain private drafts until deliberately shared. Record why you skip a step or change scope in the team's decision record rather than relying on its position in the workflow to explain the decision.

## Review, approval, and sharing

### Understand output states

| State | PM interpretation | Visible through a valid client review link? |
| --- | --- | --- |
| **Draft** | Studio work still being prepared | No |
| **Reviewed** | Submitted into the review pool; this is not proof of client approval | Yes |
| **Approved** | An approval is recorded; inspect its history to identify the studio reviewer or client signer | Yes |
| **Rejected** | Changes are required; coordinate a revision and re-submission | No |
| **Used in deck** | Marked for deck use; this label alone does not prove client sign-off | Yes |

The current application has no separate persisted “Submitted” output state. Submission moves a draft to **Reviewed**. AI critique and step completion do not replace a person's review or a client's decision.

Editing shared or approved output content or its title returns the changed output to **Draft**. Review the revision and submit it again when ready. Approval history is useful evidence, but the current product does not provide immutable, revision-pinned approval snapshots; keep an explicit record of the agreed version and the delivered files.

### Share deliberately

1. Confirm which outputs should be client-visible and check their states.
2. Open **Share review** and inspect the list of work currently visible through the link.
3. Choose **View only** or **Review, comment & approve**, and set a suitable expiry.
4. Create the link, open it to confirm the client view, then copy it into your own client communication. Entering an email address records a recipient; creating a link does **not** send an email.
5. Follow feedback in **Outputs → Client feedback**. Mark items addressed after the studio has followed up; the original feedback remains in history.
6. Revoke access when the review no longer needs to be available, and confirm the action succeeded.

Review links are dynamic project views, not frozen delivery packages. Later eligible outputs can appear through an existing link, and a revised private draft disappears from the review until re-submitted. An approval or rejection is distinct from marking its associated feedback addressed.

### Export and deliver

Available formats are PDF (`.pdf`), Markdown, Word (`.docx`), PowerPoint (`.pptx`), Deck JSON, InDesign IDML, and InDesign script (`.idjs`). Open **Outputs → Export → PDF** for a paginated document containing the full written strategy, with embedded English and Chinese fonts. PDF, Word, and Markdown are document exports; deck settings apply to presentation formats.

**Studio exports include private drafts.** The client's restricted review view does not determine export inclusion. Open every final export and verify its contents before sending it. Selective export of only approved outputs is not an established capability of the current export flow.

For InDesign delivery, arrange acceptance on a licensed recipient/test machine. Automated package and script checks do not establish that the final document opens, renders correctly, or has no overset text.

## Daily and weekly routine

**At the start of the day:** review My work, overdue steps, upcoming dates, and open client feedback. Check that the next active work has an owner. Resolve missing inputs or decisions before asking the team to generate more material.

**Before a client review:** read the outputs, confirm which revisions are being discussed, check link permissions and expiry, test the client view, and state the decision you need from the client.

**At the weekly review:** compare agreed scope with saved deliverables; confirm next owners/dates; list unresolved decisions, review requests, and delivery risks. Workflow progress is supporting information, not a substitute for checking the actual work. Keep project budget and contractual milestones in the team's agreed commercial tracker.

Use this short update template in your existing tracker or meeting notes. It is a suggested format, not a new application feature:

```text
Project / reporting date:
Delivery lead / client decision-maker:
Health: on track / at risk / blocked
Completed and reviewed this period:
Current deliverable and version:
Next milestone / owner / due date:
Client decisions needed / decision deadline:
Open feedback and follow-up owner:
Scope changes or dependencies:
Risks / mitigation / accountable person:
Next update date:
```

## Delivery and release readiness

Treat client content acceptance and application release acceptance as separate decisions.

### Client-project handover

- [ ] Scope and required deliverables are accounted for; omissions are agreed.
- [ ] A person has checked strategic accuracy, specificity, consistency, and both languages where applicable.
- [ ] The required client decisions and any exceptions are recorded.
- [ ] Delivered titles, versions, file names, and recipients are listed in the handover record.
- [ ] Actual exported files have been inspected for content, layout, fonts, and private drafts.
- [ ] Native InDesign acceptance is recorded if that format is part of delivery.
- [ ] Outstanding feedback and next actions have named owners.
- [ ] Review-link access and expiry match the remaining review period.

### Application release handoff to engineering

Ask the release owner for the exact version/commit, target environment, test evidence, open issues, deployment decision, and rollback/recovery plan. Define acceptance around user tasks: create a project, save a brief, generate and stop a response, save an output, review it as a client, and inspect an export.

The [release checklist](docs/release-checklist.md) covers paid-provider verification, deployment/proxy behavior, usage reconciliation, bilingual delivery, and customer-side InDesign acceptance. Local browser tests alone do not establish production readiness. This README does not authorize or claim a deployment.

The [14 November visual implementation record](docs/marc-chantal-implementation-2026-11-14.md) documents the recent design update and its validation. Treat that as evidence for the work checked at that time; later code changes need their own checks. The [roadmap](docs/roadmap-beyond-phase-18.md) is a historical proposal containing ideas that may overlap later implementation, not a committed release schedule.

## Current limits and troubleshooting

| Situation | What to check / who follows up |
| --- | --- |
| Preview responses instead of real AI work | Check Settings → AI connections; ask the application owner to verify the selected provider |
| A teammate cannot find a project | Confirm the project belongs to the intended organization and the person's membership is active |
| A teammate can read but cannot edit | Check whether their studio role is Viewer; assignment alone does not change permissions |
| An approved direction disappears from client review | Check whether a new edit returned it to Draft; inspect and re-submit the intended revision |
| A client cannot open a link | Check expiry, revocation, and whether the URL is reachable from the client's network |
| A save or generation fails | Keep the draft, read the inline error, retry when appropriate, and record the affected action |
| A designer needs only client-approved content | Inspect the export; do not assume review-link filtering also filters studio exports |
| Two people need to edit the same output | Coordinate a single active editor; live change notices are not conflict-free simultaneous editing |

For an engineering issue, provide the environment URL, project/output identifier, browser and screen size, steps to reproduce, expected behavior, actual behavior, time observed, and impact on the delivery. Attach a suitably redacted screenshot when useful. Use the team's existing issue tracker; no automatic ticket creation, email delivery, or notification channel is implied by this guide.

## Documentation map

| Document | Use it for |
| --- | --- |
| [Main README](README.md) | Technical setup, local demo, feature inventory, and container checks |
| [User flow](docs/user-flow.md) | More detailed product walkthrough; confirm UI labels against the current app |
| [Release checklist](docs/release-checklist.md) | Environment-specific verification and delivery acceptance |
| [Design system](DESIGN.md) | Current typography, colors, components, layout, and interaction expectations |
| [UI alignment and navigation review](docs/ui-alignment-review-2026-11-16.md) | Current menu, responsive layout, keyboard-navigation fixes, and validation |
| [Live-reference design correction](docs/marc-chantal-live-reference-2026-11-16.md) | Current design scope, measured reference details, and recorded validation |
| [Architecture](docs/architecture.md) | Engineering orientation; implementation and newer release records take precedence over dated defaults |
| [Workflow source of truth](docs/source-of-truth.md) | Where workflow instructions are maintained and how changes reach the product |
| [InDesign guide](docs/indesign-plugin.md) | Companion panel integration and host-specific delivery details |

Keep this guide current when navigation, permissions, review visibility, exports, or release ownership changes. Update the reviewed date after checking the affected behavior; do not label roadmap proposals as delivered features.
