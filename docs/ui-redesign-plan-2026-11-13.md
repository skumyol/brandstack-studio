# BrandStack Studio UI redesign plan

Prepared: 2026-11-13; reviewed and visual preview verified: 2026-11-14. Status: implementation proposal. Scope: the entire web UI and companion InDesign panel, with the daily studio workspace first. This document specifies future work; it does not claim the redesign has shipped.

## 1. Outcome and product premise

Make it easy for a strategist to open a project, understand the current step, write or revise a strategy, save a useful result, and share the correct revision with a client. Every screen needs a clear primary task, readable content, predictable controls, and a recovery path. The product remains workflow-first: chat supports a project step and produces saved work.

The working diagnosis is that too much UI competes with the work. Better components help with consistent behavior, but the redesign also needs fewer permanent controls, more room for reading and editing, and shorter instructions. Treat this as a usability redesign across all surfaces, not a palette change.

Recommended direction: retain the warm paper and green identity, use compact functional navigation, reserve editorial headings for introductions and client deliverables, and give the active document or conversation most of the screen. This is a recommendation, not a user-approved visual selection.

Success means:

- A returning user can find the current step and start writing without selecting an agent or model.
- Editing an output happens in a readable document view, with versions and feedback adjacent when requested.
- The mobile keyboard does not cover Send, Stop, Save, or the last line being edited.
- A new user can create a project with a name and type; optional setup is deferred.
- Users can distinguish private drafts, shared revisions, studio review, and client approval at the point of action.
- Common controls behave consistently with mouse, keyboard, touch, and screen readers.

## 2. Evidence and limits

Baseline inspected: current dirty worktree on `main`, HEAD `9dc52e9`. Many web files already contain uncommitted changes. Preserve those changes and rebase this plan against the actual worktree before implementation. File line numbers below are discovery anchors and may move.

The installed stack is Next.js 16.4.6, React 19.3.1, Tailwind 4.3.5, TypeScript 7.0.2, Lucide, dnd-kit, and Playwright. There is no shared `components/ui` component layer or shadcn configuration in the inspected tree. `globals.css` has six shared control/surface classes, while most complex interaction behavior is implemented inside feature components.

| Evidence | User impact | Planned response |
| --- | --- | --- |
| `app/projects/[projectId]/page.tsx:132` stacks TopNav, project toolbar, BriefEditor, thinking tabs, and chat controls | The task area starts below several layers of chrome | Compact project header and one task toolbar; brief opens separately |
| Same page: grid is `270px minmax(0,1fr) 340px` starting at 1280px | At 1280px the center gets 670px before internal padding | Width-aware two/three-pane layout; outputs browser optional |
| `components/workspace/ChatPanel.tsx:857` has model, agent, thread, New, Clear, and cross-project search controls | Routine writing begins with configuration and management choices | Keep conversation title and AI options trigger; move management into menus |
| `ChatPanel.tsx:1020` combines tips, context counts, suggestions, and next-step guidance in the empty state | Instructions dominate the place where the answer will appear | One sentence, up to two short starter actions, optional guidance |
| `OutputLibrary.tsx:250` through end places export configuration, category pills, editing, statuses, critique, versions, approvals, and comments in the sidebar | Dense controls and tiny editing surface obscure the document | Dedicated output detail/editor with contextual actions |
| `WorkflowSidebar.tsx:360` has owner, date, long status guidance, completion, and skip in a fixed footer | Navigation and step administration compete for space | Keep progress and steps; move details to a popover/sheet; short completion footer |
| `BriefEditor.tsx:240` has a nested editor capped at 280px with form/MD, generation, save, and history controls | Small nested scrolling region makes longer briefs awkward | Full-height brief view with explicit save and version history |
| `app/projects/page.tsx:125` shows a large introduction, statistics, MyWork, then all projects | Finding a project takes more scanning and scrolling | Start with Projects, search, New project, then the list; compact optional My work |
| `app/settings/page.tsx:164`, `AISettings.tsx`, `StudioDefaults.tsx` place many settings sections in one long page | Users must scan unrelated configuration to find a task | Section navigation with isolated forms and dirty-state protection |
| `StudioDefaults.tsx:244` asks users to supply workflow/brief JSON | Product configuration exposes internal representations | Workflow builder and brief default fields; optional advanced JSON escape hatch |
| `ModelPicker.tsx:52` manually implements portal placement, outside click, focus, and search | Each feature owns subtle keyboard and viewport behavior | Shared searchable selection primitive with preserved model metadata |
| `globals.css:30` uses uppercase tracked labels; feature controls frequently use 11–12px text and round pills | The information hierarchy is uniformly small and visually busy | Sentence-case labels, 14px functional text, restrained badges |
| `DESIGN.md` still points to `tailwind.config.ts`; current Tailwind setup is CSS-first | Implementers can change the wrong source of truth | Correct design documentation during the foundation phase |

These are code-supported findings. Rendered checks use controlled fixture data and are recorded in the evidence addendum below; fixture checks establish layout, not production data or API health. No claim is made that every control is functionally broken. Existing regression tests show many deliberate recovery and permission behaviors that must survive the redesign.

## 3. Component and design resources

[Beautiful UI](https://github.com/Kainiko943/beautiful-ui) supplies agent design guidance, platform adapters, examples, and verification guidance. Use its repo inspection, visual direction, state coverage, and handoff approach. It is not a runtime React component kit. Do not add it as an npm UI dependency or install global skills merely to complete this plan.

| Candidate | Role and fit | Decision |
| --- | --- | --- |
| [shadcn/ui](https://ui.shadcn.com/docs) | Editable component source that can adopt the existing Tailwind setup and studio identity | Recommended component distribution approach; vendor only the components used |
| [Base UI](https://base-ui.com/react/overview/about) | Unstyled React interaction primitives; includes combobox, dialog, menu, field, and tabs | Recommended primitive family for a fresh shadcn setup, subject to the compatibility spike below |
| [Radix Primitives](https://www.radix-ui.com/primitives/docs/overview/introduction) | Accessible low-level primitives suitable for incremental adoption | Viable fallback if the spike finds a concrete Base UI blocker; choose one family consistently |
| [React Aria](https://react-aria.adobe.com/) | Accessible interactions and internationalization with custom styling | Strong alternative for a broader accessibility-focused rebuild; defer unless the spike exposes unmet interaction requirements |
| [shadcn AI Elements](https://ui.shadcn.com/docs/ai) | Reference compositions for message, model-selection, and prompt controls | Evaluate isolated UI compositions only; preserve BrandStack's existing API and streaming transport |
| Existing Lucide and dnd-kit | Icons and pointer/keyboard workflow reordering are already integrated | Retain; standardize sizing and the surrounding controls |

Library capabilities do not guarantee accessibility of the composed application. The compatibility spike must exercise the actual installed React/Next/Tailwind versions, focus restoration, SSR/hydration, portal layering, model search, mobile viewport, and existing test runner. Pin the selected CLI and package versions in the implementation PR. Do not copy a starter's global theme over the existing CSS.

Avoid adding animation galleries, a second visual design system, a rich text editor framework, a data-table framework, or an AI SDK as part of the foundation. Each new dependency needs a concrete requirement the chosen stack cannot meet.

### Alternatives considered

| Approach | Scope, effort, risk | Assessment |
| --- | --- | --- |
| Restyle existing utility classes | Roughly 2–4 engineering days; lowest migration risk | Helps appearance but retains crowded layout and repeated interaction code; incomplete outcome |
| Shared primitives plus progressive screen redesign | Roughly 17–29 engineering days plus user review; moderate integration risk | Recommended; improves every surface while preserving domain behavior |
| Replace the frontend with a new framework or full application kit | Roughly 5–8+ weeks; highest regression and integration risk | No evidence that a framework replacement is needed |

Estimates assume one engineer familiar with the app, existing local setup, and available review feedback. They are planning ranges, not execution guarantees.

## 4. Information architecture and layout

The studio has Projects and Settings. A project has Work, Brief, and Outputs. Work shows the workflow and the selected step's conversation. Feedback and decisions are project-level review tools reachable from Outputs and a labeled project menu. Sources are reachable from Brief and an attachment/source entry in Work. Present, Export, and Share have distinct destinations and accessible labels.

```text
Projects -> Project
             +-- Work -> choose step -> conversation -> save output
             +-- Brief -> edit / generate suggestions / history -> save
             +-- Outputs -> output detail -> edit / review / versions / comments
             +-- Sources -> upload / read board / save analysis
             +-- Feedback -> linked output revision -> follow-up / decision history
             +-- Present / Export / Share

Client link -> shared work -> comment OR signed decision
                         -> guided presentation / live session
```

Keep the existing project route. Use validated URL query parameters for active view, step, and selected output where practical; retain the current `?step=` entry used by My work. Invalid view/step/output values fall back to a useful view without losing a local draft. Browser Back restores the prior selection. Reuse existing API routes and permission checks.

### Desktop Work view, 1440px and wider

```text
+--------------------------------------------------------------------+
| Projects / Morrow House        Work  Brief  Outputs    Share  More   | 56px
+---------------------+----------------------------------------------+
| Workflow       3/16 | Positioning                  Complete step   | 48px
|                     +----------------------------------------------+
| Intake           ✓  | Strategy conversation          AI options     |
| Audience         ✓  |                                              |
| Positioning      >  |        Readable messages and strategy          |
| Brand story         |        Main measure: about 68–76ch             |
| ...                 |                                              |
|                     |                                              |
|                     +----------------------------------------------+
| Step details        | [ Write about positioning...               ] |
|                     | Attach                         Send / Stop   |
+---------------------+----------------------------------------------+
```

Workflow navigation defaults to 232px. Work can open an optional 320–360px output browser, but only when the center stays at least 680px wide. At 1440px the 232px + 320px sides leave 888px. A full output opens in the Outputs view or a focusable detail sheet, never as a tiny inline editor. Simple CSS grid is sufficient initially; resizable panes are optional follow-up only if observed use justifies them.

### Responsive behavior

| Width | Arrangement | Key behavior |
| --- | --- | --- |
| 1440px+ | Workflow plus main work; optional output browser | Header 56px and task row 48px; optional browser auto-closes when minimum center width is unavailable |
| 1024–1439px | Workflow plus main work | Outputs opens as a separate project view; no third permanent pane |
| 768–1023px | Main work plus workflow sheet | Keep visible step trigger, active step title, and project view navigation; sheets do not push content offscreen |
| 375–767px | One full-width active view | Single compact project header, scrollable view navigation if needed; workflow in a sheet; project actions in a menu |
| 320px / 200% zoom | Reflow into one column | Names wrap where needed; tables scroll locally; controls remain reachable without page-level horizontal scroll |

Use dynamic viewport units, safe-area insets, and one scroll owner per active reading/editing region. Flex/grid children need `min-height: 0` and `min-width: 0`. Reserve space for the composer without absolute positioning over messages. On keyboard open, ensure the composer remains visible and can scroll into the visual viewport; verify on a real iOS/Android browser because desktop viewport resizing is insufficient.

Brainstorm remains a visible mode inside Work, labeled “Explore” only if usability testing supports that rename. Default new and returning projects to the active step conversation. Keep an explicit Brainstorm entry, its saved context behavior, and its drafts. Do not silently merge the different prompts, threads, or API endpoints.

## 5. Visual system and component contracts

Extend `DESIGN.md`; the values below are proposed implementation tokens. Preserve the existing palette: paper `#F7F7F2`, surface `#FFFFFF`, secondary surface `#EEEFE8`, ink `#202D28`, secondary text `#666D65`, border `#DCDFD5`, primary action `#365B47`. Define tested semantic colors for success, warning, error, and information, including foreground/background pairs and non-color indicators.

| Foundation | Specification |
| --- | --- |
| Type | Arial/Helvetica functional UI; Georgia only for editorial/client titles. Retaining these is intentional alignment with `DESIGN.md`. 14px UI, 16px reading and mobile input, 12px minimum metadata; no 10–11px task text |
| Hierarchy | Page title 28–32px, project title 18–20px, section heading 16–18px, labels 14px sentence case; avoid 60px display headings in daily tools |
| Reading | 1.6–1.75 line height; 68–76ch strategy measure; headings, lists, tables, and code wrap or scroll locally |
| Spacing | 4px base; use 8/12/16/24/32px. Dense rows 48px desktop and at least 52px touch |
| Controls | 36px desktop visual control with at least 44px touch target where appropriate; 44px touch inputs/buttons; 44x44px icon-button hit area on touch |
| Shape | 6px controls, 8px panels/dialogs; pills reserved for compact status, not every action |
| Surfaces | Background, work surface, floating surface; borders separate areas. Avoid a card around each paragraph or toolbar |
| Icons | Lucide, 16px in controls and 18–20px for navigation, one stroke treatment; icon-only controls need an accessible name and focus/touch-accessible explanation |
| Motion | 120–180ms opacity/position transitions for feedback and opening surfaces; honor reduced motion; avoid ornamental entrance animation |

Important migration trap: current `text-muted` means text color `#666D65`. In common shadcn themes, `muted` means a surface and `muted-foreground` means text. Audit and migrate these usages deliberately. Similarly distinguish the current green `accent` from a subtle hover/selection surface. Introduce semantic tokens and temporary aliases; do not redefine existing color names globally while old consumers remain.

### Component inventory

| Local component | Standard behavior | Replace or serve |
| --- | --- | --- |
| Button / IconButton | primary, secondary, ghost, destructive; size; pending; disabled; link composition without nested interactive elements | Shared studio-button classes and one-off action pills |
| Field / Input / Textarea / NativeSelect | visible label, help/error IDs, invalid state, first-error focus, stable pending dimensions | Auth, project creation, brief, provider and branding forms |
| Dialog / AlertDialog / Sheet | title, description, focus containment, Escape, return focus, overflow, scroll lock | Sharing, signature, deletion, mobile workflow, output details |
| Menu / Popover / Tooltip | keyboard navigation, dismissal, collision handling, touch-accessible alternatives | Chat management, AI options, output actions, project menu |
| Combobox | input focus, arrow navigation, selected label, loading, empty, failed, retry, viewport constraints | Model catalog and large owner lists |
| Tabs / Collapsible | correct semantics and keys; preserve panel drafts; deterministic focus on view change | Project views, thinking mode, optional guidance |
| Badge / Progress / Alert / Status | consistent severity; text and icon; restrained live announcements | Step state, sharing visibility, AI connection, validation |
| Skeleton / EmptyState / ErrorState | meaningful area-level state, one recovery action, content remains readable during optional failures | All asynchronous panels |
| ProjectRow / WorkflowItem / OutputRow | compact, consistent metadata and one main action | Project list and navigation |
| Message / Composer / AttachmentTray | readable content, copy/save, send/stop, upload failures, draft retention | Chat and Brainstorm |
| OutputDocument / RevisionHistory / ReviewActions | full reading width; explicit version and visibility; role-aware actions | OutputLibrary, client review, read-only workspace |
| SettingsSection / SaveBar | scoped dirty state, save/cancel, pending and failure recovery | Branding, AI, team, templates, defaults |

Keep primitives in `apps/web/components/ui/`; keep domain compositions in their existing feature directories. A primitive receives values and event handlers, never project IDs or API calls. Prefer native controls for small simple option lists. Do not wrap every primitive in another abstraction.

## 6. Screen-by-screen specification

### Projects and creation

First screen: “Projects”, search, a compact type filter/sort, New project, and project rows. Each row shows name, client/market, current step, progress, and recent activity in at most two text levels. Keep rows as links; place any separate row actions outside that link. My work becomes a compact optional section with assignment and due state; it must not delay the main list. Remove the large statistics strip from the primary path; retain useful counts in a secondary overview if needed.

New project opens a dialog or full-height mobile sheet: name, type, and organization when applicable. “More options” contains client, market, operator, template, and deck style. Template selection can set project type visibly. A failed create keeps every value; double submit creates one project. First-time empty state has one sentence and New project. A filtered empty state retains filters and offers Clear filters.

### Work, conversation, and Brainstorm

Step title and completion are visible. The conversation toolbar shows thread title, New chat, and AI options. The AI options popover holds model and agent choices with the current automatic behavior explained in one line. An explicit model selection stays explicit. Hermes-disabled model selection explains why. The thread menu owns rename/delete/clear; destructive actions use focused confirmation. Search projects lives in a labeled project command/search surface, with a normal visible button even if a shortcut exists.

The composer has one writing field, Attach, and Send or Stop. Attach opens file/image choices while preserving paste/drop behavior. Pending uploads show filenames, progress if available, errors, retry, and remove. Send uses Enter, Shift+Enter inserts a newline, and IME composition never submits. While streaming, Stop stays reachable. Do not auto-scroll a user who is reading earlier content; expose Jump to latest. Saving an answer shows a pending state and links to the resulting output. Copy/save actions are available on focus and touch, not hover alone.

Assistant content is a reading surface with a quiet separator; avoid nested cards around every response. Validation, critique, tool status, provider/model metadata, and partial-stream diagnostics expand under a labeled Details control. An actionable error stays visible without expanding Details. Empty state: step title, one sentence, up to two starter actions; fuller playbook under Step guidance.

Preserve transport parsing, abort-before-headers, retry/resume distinction, image support, pagination order, preview-mode honesty, context isolation, and project/step/thread guards. Extract a small presentational Composer and Message first. Move transport into a hook only when needed to preserve state across the new views; do not rewrite networking during visual extraction.

### Workflow and step review

Navigation shows step name plus one quiet status mark. Active selection is unmistakable without a badge on every row. Completed, skipped, upcoming, active, and parallel/in-progress statuses remain distinct in text accessible to assistive technology. Edit workflow enables drag handles and remove controls, with keyboard reordering and failure rollback. Keep all existing configurable steps; grouping them into phases is optional presentation, not a changed workflow model.

Step details contains owner, due date, and short status guidance. Start early, reopen, skip, and complete remain available according to existing transitions. Completion reads “Complete step”; a confirmation or adjacent summary can name the next step when relevant. Completed-step view summarizes agreed work, opens saved outputs and conversation, and exposes Reopen. Completion errors leave the current work visible and retryable.

### Brief and sources

Brief becomes a full-height project view. Sections navigate or collapse without capping the editor at 280px. Use Form and Markdown labels. Keep manual Save changes initially; avoid introducing autosave conflict semantics in the same migration. Show “Unsaved changes”, pending, saved, and retry at the section boundary. Warn before a route change that would discard a draft; canceling the warning restores focus.

Draft from conversations offers a review of proposed field changes before saving. Preserve manually edited fields and current version behavior. History opens alongside the document or as a sheet. Restoration identifies the version and does not destroy an unsaved draft without a deliberate choice.

Sources has a file list and visual board, upload/drop action, type/size, preview/download, and confirmed removal. Partial upload failures keep successful uploads and identify each failed file. Board analysis shows the selected scope and “Analyze board”; model and technical limits belong in Details. Its generated analysis can be saved as an output. Source upload and chat attachment remain distinct concepts with clear labels.

### Outputs, editing, feedback, and decisions

Outputs is a list/detail view. A list row shows title, type, latest revision, review state, and “Studio only” or “Shared with client”. Selecting it opens a 68–76ch document. Primary actions depend on state: Edit for drafts, Submit for review when ready, review actions for authorized reviewers. History, Comments, Critique, Export, and other management actions live in predictable tabs or menus adjacent to the document.

Status is not a freely editable colored select in the list. Use domain actions that call the existing endpoints, with progress and a clear result. Dedicated review endpoints enforce different rules from generic status updates; inspect actual endpoint permissions rather than assuming the generic endpoint enforces a lifecycle. A generic badge click must not publish work. Keep a complete action map:

| Existing status/capability | New destination | Behavior to preserve |
| --- | --- | --- |
| Draft -> submit | Primary action in output detail | Dedicated review endpoint and visible sharing consequence |
| Reviewed -> approve / reject | Review actions for authorized roles | Comment/signature behavior and review history |
| Rejected -> revise / return to draft | Edit or Return to draft in detail actions | Explicit recovery; preserve existing permissions |
| Reviewed/approved/used in deck -> draft | Withdraw from review in detail menu, with confirmation | Explain loss of client visibility; use existing status API where authorized |
| Mark used in deck / change deck inclusion state | Deck action in output detail and deck editor | Preserve `used_in_deck` behavior, not just the four primary review actions |
| Any other existing generic status change | Advanced status action if still required by the permission/action ledger | Do not silently remove a supported action or present it as more constrained than the API |

Editing shared or approved work explains before save that the changed content becomes a private draft and must be submitted again. Show current revision alongside historical decisions, but do not attribute a historical decision to a particular revision unless the API provides that association. Current approval records and client signatures identify an output, not an immutable output version. Status reset on edit is the behavior this UI migration can preserve; guaranteed revision-bound approvals and expected-version signatures require a separate backend task. AI revisions must not overwrite text changed during generation. Preserve the original until the user accepts a proposed change. If the server has no conditional-write support, document the limitation and at least detect a refreshed remote version before overwriting; do not claim multi-user conflict resolution from a frontend-only check.

Client feedback gets its own readable inbox: sender, original message, linked output and revision if supplied, decision, and follow-up state. Clicking a feedback item opens the relevant output. Keep addressed history. Decision log distinguishes studio reviewers and client signers. Never render these tools as several independent open sections underneath every output card.

### Export, deck preview, and sharing

Export is a focused dialog: format, relevant template/style, a read-only inclusion summary, Export. Existing export endpoints read all project outputs and accept template/style options, not individual output selection. In particular, Word and Markdown can include drafts and rejected outputs; exports do not share the client portal's eligibility filter. The summary must reflect actual format behavior and warn when private drafts are included. Do not offer unsupported selection or silently filter existing exports. Selective/revision-pinned export is a separate backend enhancement. Use full format names with extensions: Markdown, Word, PowerPoint, Deck JSON, InDesign script, IDML. Preserve all six formats. Only show deck controls for formats to which they apply. Download failure keeps settings and allows retry; generation pending is distinct from downloading. History remains accessible. Deck preview needs enough width to read and edit, preserves unsaved changes when closing is canceled, and shows honest loading/error/empty states.

Share opens a review visibility summary before Create link: “Currently visible through this link”, role, expiry, optional recipient. These are dynamic project-level links, not revision snapshots: later eligible submissions can appear through an existing link, and editing an output into a private draft removes it from that review. State this in the dialog alongside the fact that creating a link does not email it. Do not imply the summary pins a snapshot. Keep copy fallback, open, expiry, and confirmed revocation. If shared-work eligibility fails to load, disable creation until checked or require a clear retry; do not present an empty summary as proof nothing will be shared. Keep Present distinct from Share and Export.

### Settings and team

Settings uses a section nav: Studio, AI connections, AI defaults/prompts, Team, and Templates/deck styles. On mobile use a section selector or navigable list. Organization context stays visible. Each form owns its loading, pending, error, saved, and dirty state. Switching organization cannot apply a pending logo or branding response to another organization.

AI connections lists provider, connection state, default model, and Edit/remove. API keys use a password input and explicit reveal; do not show stored secrets. Advanced prompts and routing stay behind clearly labeled advanced settings. Team rows show person, role, invitation state, and role-appropriate actions; preserve last-owner protections. Replace “Sure?” deletion toggles with a specific confirmation naming the affected object.

Template editing uses existing workflow step choices and labeled brief defaults. Serialize to the same JSON payload. Preserve unknown/custom values on round-trip and keep Advanced JSON for cases the form cannot represent, with parse errors tied to the field. No backend schema rewrite is required for this UI.

### Authentication, entry, and read-only views

Entry/login/register share the same controls and type scale. Login is a short form with visible labels, password-manager support, clear pending/error behavior, and intact values after failure. A marketing introduction must not make the form hard to reach on a short viewport. Read-only project views expose content, workflow progress, feedback history as permitted, and exports only where authorized. Hide mutation controls and explain the role once; continue enforcing access at the API.

### Client review and presentations

Client review is a reading experience with studio identity, project name, contents, direction title, review state, and readable content. Put Comment, Request changes, and Approve next to the relevant output. Signature dialog preserves signer name/notes on failure, blocks duplicate decisions, names what is being signed, and returns focus when closed or successfully submitted. Comment drafts stay separate per output; optional history errors never hide the work. View-only links have no decision controls.

Preserve token-based access and clear expired/revoked/unavailable states. Guided presentation retains keyboard navigation, narration cancellation on slide change, and real loading/empty/failure states. Presenter mode separates rehearsal from live, shows connection/client count, keeps reactions/questions accessible, and confirms session ending. Reconnection cannot imply the slide is synchronized until acknowledged. Client-live and presenter controls must remain usable on touch and short viewports. Maintain all existing routes, including `/client/[token]/presentation`, `/client/[token]/live`, and `/projects/[projectId]/present`.

### Companion InDesign panel

The repo also contains an HTML/JavaScript plugin UI in `packages/indesign-plugin/index.html`, `styles.css`, and `index.js`. Include it in the control migration ledger as a separate host surface. Reuse the studio's visual tokens and copy rules, but keep host-compatible native controls; do not assume React, shadcn portals, browser dialogs, or CSS features behave identically inside InDesign.

Prioritize three tasks: connect/select project, select/import or update copy, and preview/send edited copy back. Project and connection context stay visible; selected count and Import are adjacent to the output list. Group document tools into a secondary area. Use concise labels such as “Create deck”, “Apply styles”, “Check layout”, and “Preview copy-back”, with consequences near the action rather than persistent paragraphs. Keep secure session choice and sign-out discoverable, named progress/error states, local-copy preservation during updates, and the distinction between creating a review draft and overwriting approved work.

Check narrow and short docked panels, tab order, filtering/selection, refresh, disconnection, denied roles, and each document operation's pending/failure state. Extend the existing panel browser/API tests, then verify actual host behavior in InDesign. Browser screenshots cannot establish document import/update fidelity, secure credential storage, or native host compatibility. The layout preview accompanying this plan does not model this host surface.

## 7. Copy reduction rules

Shorten interface text without truncating the strategy itself. Remove repeated explanations after the first relevant decision. Keep consequences, permissions, and error recovery explicit. Default budgets: action 1–3 words, helper one sentence of roughly 12–18 words, empty state one title plus one sentence and one action. These are editing targets, not hard limits for consent or dangerous actions.

| Current | Proposed |
| --- | --- |
| “Pick up a brief.” plus project explanation | “Projects” |
| “The process” then “Workflow” | “Workflow” |
| “Mark complete and continue” | “Complete step” |
| “Start this step now” | “Start step” |
| “Auto (step-aware)” | “Auto” with explanation inside AI options |
| “Draft from conversations” | “Draft from chats” |
| “MD” in editing mode | “Markdown” |
| “Client-ready short version” | “Shorten for client” |
| Long persistent explanation of advancing workflow | “Next: Brand story” at completion |
| “Save *” | “Save changes”, separate “Unsaved changes” status |
| “Sure?” | “Delete [template name]?” in confirmation |

Do not shorten “Share review” to an unexplained icon, merge “Approve” with “Save”, or hide external visibility consequences in a tooltip. Show file formats clearly. Use real empty states, not invented usage data or decorative example projects.

## 8. State, accessibility, and error contracts

| Surface | Loading | Empty | Failure and recovery | Success / partial state |
| --- | --- | --- | --- | --- |
| Project list | Stable row skeletons | Create project | Inline retry; filters preserved | Rows usable when optional stats/My work fail |
| Workspace | Header and task skeleton | Missing steps: explanation and workflow setup for editors | Core project retry; optional panel failures isolated | Last good content remains during refresh |
| Brief | Section skeleton | Write brief / draft from chats | Fields retained; inline retry | Saved snapshot separate from dirty fields; generated suggestions identified |
| Conversation | History status, separate sending state | Two starter actions maximum | Send error keeps text/files; retry vs resume reflect server state | Partial answer labeled; Stop retains available text |
| Model selection | Catalog loading in popup | No matches with Clear search | Retry catalog; curated choices remain | Selected model survives failed optional catalog |
| Workflow | Current step remains visible during mutation | Configure workflow | Roll back reorder/status and show retry | Success moves to returned active step; parallel states kept |
| Sources | File list skeleton | Upload source | Per-file retry and confirmed removal | Successful files remain after partial batch failure |
| Outputs | List/detail loading separately | Save a reply as output | Document/draft preserved; retry current operation | Saved/created output identified; versions and visibility updated |
| Review/decisions | History loading separately | No reviews yet | Decision error stays with draft/signature | Current status resets on edit; historical decisions shown without invented version attribution |
| Export/deck | Generating/loading state | No project outputs / no deck content | Retry keeps format/style and editor draft | Actual inclusion explained, including drafts; history refresh isolated |
| Sharing | Links and inclusion checks independent | No links; no eligible shared work | Inline retry; create/revoke duplicate guard | Link created/copied/revoked distinguished |
| Settings/team | Per-section status | Add provider / studio / invite as authorized | Keep edits and file choices | Notice scoped to submitted organization and section |
| Client portal | Reading skeleton | No shared directions | Access failure differs from network retry | Shared work stays visible if optional feedback fails |
| Presentation | Slides/session loading | No eligible slides | Retry/reconnect; clear offline indication | Rehearsal/live/ended distinct; narration stops on change |
| InDesign panel | Connection/project/action status near affected task | Select project / no matching outputs | Credentials/selection/local document edits preserved as appropriate; explicit retry | Import/update/copy-back results distinguished; no implication of overwritten approvals |

Global rules: use 4.5:1 normal-text contrast and 3:1 large-text/UI indicators as design targets; check actual pairs. Labels persist above inputs. Tabs use the chosen primitive's keyboard behavior; navigation links remain links. Menus support arrows and Escape. Dialogs trap focus and restore it to a valid trigger; if that trigger disappears after a state transition, focus the relevant document heading. Only the topmost layer handles Escape. No critical information depends on hover, color, animation, or a toast.

Announce completed actions and failures politely, with urgent alerts only when necessary. Do not announce every streamed token. Preserve reading position. Skeletons and pending labels must not resize toolbars unexpectedly. All async actions guard duplicates and ignore responses for an outdated project, organization, step, thread, or output revision.

### Failure modes and rescue registry

| Failure | Handling | User sees / verification |
| --- | --- | --- |
| `ApiError` 401/403/404 | Existing authentication/access rules; keep safe local draft where possible | Login/access explanation; no unauthorized content flash |
| 422 validation | Field-level errors plus summary; focus first invalid field | Specific correction, intact input |
| 429 / transient 5xx / network error | Existing API error plus explicit retry; do not auto-retry mutations blindly | Scope-specific error and pending cleared |
| Stream interrupted / terminal provider error | Preserve parser and transport distinction; offer Resume or Retry as appropriate | Partial answer or retained request; no fake completion |
| Abort while waiting for headers | Existing AbortController ownership retained across layout changes | Stop works immediately; no later stray message |
| Malformed/empty AI response or refused request | Keep explicit outcome and no empty saved-answer placeholder | Actionable result; user can revise or retry |
| Stale response after project/thread/org switch | Generation/request guards and correct identity keys | Current view unaffected; newer local text survives |
| Shared output edited | Preserve existing private-draft/review reset semantics | Visibility and approval consequences before save |
| Clipboard denied / download failed | Selectable link / download retry with settings retained | Manual copy or Retry download |
| Concurrent remote edit | Detect available version change; explicit conflict choice | No invented claim of guaranteed conflict safety |
| Nested popup/keyboard/viewport resize | Shared primitives plus tested focus/scroll policy | Active control remains visible; Escape closes one layer |

## 9. Engineering design and reuse

```text
Existing API / cookie auth / SSE / WebSocket
                   |
           lib/api.ts and existing feature logic
                   |
    Project state + scoped drafts + stream ownership
                   |
       Domain compositions (Work / Brief / Outputs)
                   |
      Local components/ui and semantic CSS tokens
                   |
            One chosen primitive family
```

Reuse: `lib/api.ts` types/errors, existing output lifecycle endpoints, `MarkdownText`, upload validation, workflow reorder behavior, `AIConnectionNotice`, permission-aware read-only views, existing presentation/narration libraries, and regression fixtures. Extract layout from behavior in small changes. `ChatPanel` is 1,218 lines at inspection; the useful seam is Message/Composer/toolbar presentation before moving transport. Preserve cancellation and cleanup ownership.

Keep draft state keyed by project + step + thread or output, as appropriate, above any panel that can unmount. Keep visited Work/Brainstorm conversation instances mounted under the project shell when switching Brief/Outputs; preserve their current streaming ownership rather than aborting implicitly through unmount. While a response runs outside Work, show a project-level “Response in progress” indicator with Stop and Return to conversation. There must be exactly one connection for the active request. Stop remains reachable in every project view; resize and view changes cannot restart or duplicate the stream. Actual project navigation aborts the old request and retains the same cleanup/identity guards as today. Retain manual save for documents. Do not persist secrets or client tokens to localStorage. If session draft persistence is added, define retention and clearing explicitly; a layout migration alone does not justify storing sensitive strategy content indefinitely.

```text
Read path: route params -> validate -> existing API -> loading/content/error
                           |                              |
                        invalid link                   optional panel fails
                           |                              |
                       safe fallback                 keep main document

Write path: local draft -> validate -> pending -> existing mutation
                ^           |           |                |
                |       field error     +-- failure -----+
                +---- retain draft, explain, retry         |
                                                success -> update snapshot
                                                           preserve newer typing

Overlay: closed -> open -> editing -> pending -> success / failure
                    |        |           |          |
                  Escape   cancel    guard repeat   retained input
                    +--------+----------------------> close -> return focus
```

Avoid new backend endpoints, database migrations, global state packages, or an application-wide query/cache migration in this effort. If output conditional writes or persistent workspace preferences need an API change, isolate it as a separate explicit task. Existing API permissions remain authoritative; a hidden button is not access control.

## 10. Execution sequence and release gates

Implement one end-to-end slice at a time and update a route/control migration ledger. Phase 0 must produce a row for every existing action with old component/action, new destination, permitted roles, draft/stream persistence, API contract, and verification reference. Include small capabilities such as logout, workflow reorder recovery, Brainstorm PDF context saving, category filtering, and deck editing/reordering. A slice cannot pass its exit gate while one of its actions lacks a destination and behavior check. Baseline affected routes before edits; keep the current worktree changes intact. Stated durations include integration and appropriate regression checks.

| Phase | Work and files | Dependency | Exit gate | Estimate |
| --- | --- | --- | --- | --- |
| 0. Baseline and compatibility | Capture realistic small/large/empty/error fixtures; map every route/control; spike Dialog, Combobox, Tabs with actual stack; review proposed layout | None | Evidence and pinned component choice; one complete keyboard/mobile interaction | 1–2 days |
| 1. Foundations | `globals.css`, `components/ui/*`, `components.json`, small utils if required, `DESIGN.md`; primitive state gallery | 0 | Tokens including muted/accent migration work on an old and a migrated screen; no theme reset; focused keyboard checks | 2–3 days |
| 2. Work slice | Project page, TopNav, WorkflowSidebar, ChatPanel, BrainstormPanel, ModelPicker, StepReview, ReadOnlyWorkspace | 1 | Project -> choose step -> write -> Stop/retry -> save -> open saved output, with draft preservation at all widths | 3–5 days |
| 3. Brief and sources | BriefEditor, SourceMaterials, UploadPreview; navigation/draft state | 2 | Long brief readable, generation/restore preserves edits, partial uploads recover | 2–3 days |
| 4. Outputs and delivery | OutputLibrary, OutputComments, feedback/decision panels, DeckPreview, export history, ClientSharing | 2–3 | Edit -> review -> client visibility -> export/link; revisions and permissions correct | 3–5 days |
| 5. Collection, auth, settings | Projects, MyWork, login/register/entry/AuthShell, settings/AI/team/defaults/branding preview | 1; fit final project navigation | Create project and configure provider/template without JSON in normal flow; org drafts safe | 2–4 days |
| 6. Client and presentations | Client routes/layout/feedback/signature/slideshow/narration, presenter and client-live surfaces | 4 | Real role/expiry/revision checks and complete client decision; live reconnect/narration verified | 2–3 days |
| 6b. InDesign companion | Plugin HTML/CSS/JS, shared token mapping and panel tests | 1 and 4 | Panel filtering/import/update/copy-back remain usable; native host verification recorded | 1–2 days |
| 7. Consolidation and usability | Remove migrated classes/duplicates; all-route visual and interaction review; documentation and bundle comparison | All | Full acceptance matrix, no mixed legacy controls in migrated routes, user task review | 1–2 days |

Phases 2–6b can be separate small PRs containing coherent user flows. Every PR must include loading/empty/error/permission states, not defer them to phase 7. Total rough range: 17–29 engineering days; some phases may overlap after foundations, but streaming and output lifecycle changes should have one owner each.

Rollout: ship additive tokens/primitives first, then complete routes/slices. Use a development/staging feature switch for the workspace while incomplete. Never switch layouts while a live stream, pending signature, or unsaved editor is active. Keep existing API payloads compatible so rollback can redeploy the previous frontend. Remove the switch and legacy code after the final gate; avoid maintaining two permanent UIs.

Rollback each slice by reverting its frontend commit while leaving backward-compatible primitives/tokens. Verify login, open project, send/Stop, save output, and client review after rollback. No data rollback should be required because this plan does not change stored schemas.

## 11. Verification and acceptance criteria

### Usability gates

Use the same fixture and view state for before/after measurements. Count permanent visible actions outside the main content, not dynamically shown document actions. Target at least a 40% reduction in persistent workspace controls/help text while keeping all capabilities discoverable. Record actual counts; a percentage alone does not prove usability.

- At 1440x900 and 1280x800, normal Work view has a compact header and task toolbar, center width at least 680px, readable message measure, and a reachable composer. Mobile Work at 375x812 shows current step and composer without scrolling past setup controls.
- Top-level chrome in the proposed desktop workspace targets 104px excluding the conversation's local toolbar; opening optional context must not progressively consume the work area.
- Primary tasks require no model/agent configuration. Open output and edit takes one selection plus Edit; Share and Export are directly labeled in the project view/menu.
- Touch actions have at least 44x44px hit areas, including attachment, close, delete, reorder alternatives, and signature controls.
- No page-level horizontal overflow at 375, 768, 1024, 1280, and 1440px; also inspect 320px and 200% browser zoom. Wide document tables may scroll in their own region.
- With 16 workflow steps, 100 outputs, 100 chat messages, long names, tables, mixed English/Chinese text, and empty/error states, primary controls remain reachable.
- Switching Work -> Brief -> Outputs and resizing during a stream keeps one active response; its Stop action works outside Work and returns no duplicate or cross-step content.
- Five representative strategists attempt create project, resume current work, save/edit output, find feedback, and share reviewed work. Target at least 4/5 completing each unassisted; any failure to understand visibility or approval consequences blocks release regardless of score. If participants are unavailable, report that gap instead of calling the redesign user-validated.

### Test coverage map

| Risk / flow | Existing coverage to retain | New assertions required |
| --- | --- | --- |
| Responsive workspace, SSE chunk boundaries, early Stop, attachments, stale history | `studio-experience.spec.ts`, `chat-polish.spec.ts`, `source-materials.spec.ts` | Draft survives view switch/resize; AI options keyboard selection; zero overlay/composer obstruction |
| Brainstorm/chat separation and prompt behavior | `studio-experience.spec.ts`, `studio-ai-connection.spec.ts` | Default Work opens active step, Brainstorm stays explicit and state remains separate |
| Brief generation, restore, editor safety | `brief-output-polish.spec.ts`, `live-revisions.spec.ts` | Full-height editor, dirty navigation guard, restore choice, newer typing preserved |
| Output review/export/revision lifecycle | `qa-output.regression-1.spec.ts`, `decisions-exports.spec.ts`, `studio-feedback.spec.ts`, `indesign-panel.spec.ts` | Detail shows current version/visibility, full status action map, status reset on edit, honest historical attribution; export inclusion matches API |
| Project create/filter/My work/planning | `studio-experience.spec.ts`, `studio-planning.spec.ts`, `settings-templates.spec.ts` | Optional fields hidden until requested; failure and retry retain values |
| Settings/provider/org/team/branding | `settings-ai.spec.ts`, `studio-team.spec.ts`, `studio-branding.spec.ts`, `settings-templates.spec.ts` | Section/org navigation retains scoped drafts; template form round-trip; no secret leakage |
| Client feedback/signature/live and sharing | `client-experience.spec.ts`, `studio-feedback.spec.ts`, `live-revisions.spec.ts` | Shared primitives preserve pending/focus semantics and touch usability |
| Viewer restrictions | `studio-permissions.spec.ts` plus API permission suites | New layout does not render mutation controls; direct requests still denied |
| InDesign companion panel | `indesign-panel.spec.ts` and `apps/api/tests/test_indesign_panel.py` | Narrow-panel controls/selection/retry plus real host import/update/copy-back and document-fidelity checks |
| Shared primitive interactions | Existing tests mainly exercise feature controls | Small state-gallery browser suite for keyboard, nested Escape, focus restoration, validation, collisions |

Listed existing tests are starting points, not a statement that all needed branches are covered or currently passing. Update assertions tied to deliberate label changes to assert the user task and role, rather than CSS/class names. Use deterministic fixtures and delays; real provider calls are not needed for layout or keyboard tests.

Suggested commands, from `apps/web`:

```sh
pnpm exec tsc --noEmit
pnpm exec playwright test e2e/studio-experience.spec.ts e2e/chat-polish.spec.ts e2e/brief-output-polish.spec.ts
pnpm exec playwright test e2e/client-experience.spec.ts e2e/studio-permissions.spec.ts e2e/studio-feedback.spec.ts
pnpm exec playwright test
pnpm build
```

Run focused specs after each affected slice, then the full suite/build at consolidation. Read the installed `node_modules/next/dist/docs/` guidance before changing Next code, as required by `apps/web/AGENTS.md`. Backend prompt/LLM evaluation is only necessary if an implementation changes those contracts; this plan does not require doing so.

Mocked browser coverage must be supplemented with an isolated seeded end-to-end flow through real API authentication, project creation, output review, sharing, and client roles. Verify actual exported files open and preserve content for all six formats; screenshots of Export buttons are insufficient. Review iOS Safari/Android keyboard behavior and desktop keyboard/screen-reader behavior manually. Existing config runs Chromium only, so add explicit WebKit/Firefox coverage where supported or record manual results.

### Performance and observability

Measure before/after route JS, layout shifts, and input/scroll responsiveness with the same fixtures. Start with no more than 30KB additional gzip JS for the default Work route as a provisional budget; measure rather than assume primitive imports are free. Lazy-load deck preview, PDF processing, and detailed histories. Do not virtualize a small list by default; investigate model catalog and long-message rendering with a measured large fixture first.

UI interactions should give local feedback within 100ms where practical. Preserve actual streaming cadence and cancellation. Do not request hidden expensive panels merely because their navigation tab exists; lazy-load data but retain unsaved client state. Separate read-model refresh from stream ownership to avoid restarting connections when a sidebar updates.

Record failures using existing logging/error facilities with action, status, and request identifier when available. Avoid logging strategy text, signatures, API keys, or tokenized links. If adding telemetry, define minimal events such as output save failed, export failed, and share validation failed; do not introduce an analytics platform for this redesign. Monitor rate of failed saves and denied actions during rollout. A usable error state and reproducible browser trace remain mandatory even without telemetry.

## 12. Decision log and scope boundary

| Decision | Reason | Classification |
| --- | --- | --- |
| Keep paper/green identity, reduce display typography in tools | Existing brand is specified; evidence points first to density and hierarchy | Taste recommendation |
| Use local shadcn components with Base UI after spike | Shared maintained interactions plus source ownership | Technical recommendation; Radix fallback is explicit |
| Two permanent panes; third optional at sufficient width | Protect reading/editing space without removing workflow access | Layout recommendation |
| Keep Brainstorm explicit; default active step | Preserve distinct product behavior and make work location predictable | Product recommendation |
| Keep manual document save for initial migration | Avoid introducing unsaved/autosave conflict semantics while rebuilding layout | Engineering decision |
| Preserve all output/export/review features | Simplification relocates secondary controls instead of deleting capabilities | Scope requirement |
| No JSON in normal template setup | Existing serialization can be retained behind domain fields | Usability decision |

Not in scope for this redesign: native mobile apps, a new brand/logo, mandatory dark mode, a provider/router rewrite, new workflow intelligence, new collaboration infrastructure, a schema migration, or a full rich text editor. These do not solve the observed control/layout issues. Dark mode and adjustable pane widths can follow after the light-mode workflow is proven. Conditional-write support, immutable revision-linked signatures/approvals, pinned review snapshots, and selective export are separate API tasks, not implied capabilities of the new UI. The UI must describe today's semantics honestly.

Current state -> this plan: individually styled feature panels become one coherent task-oriented UI with reusable interaction behavior. The longer-term ideal adds stronger collaboration conflict handling, measured accessibility across assistive technologies, and ongoing task-success tracking. The redesign must not claim those capabilities until separately implemented and verified.

## 13. Plan review and delivery status

The requested deliverable is an in-depth plan. Completion of this document does not mean the product UI is fixed. Application source and existing uncommitted changes are outside this planning change.

Review must check strategy/scope, design hierarchy/states, then architecture/testing/performance. External review findings and rendered observations are appended below. The full automated pstack review pipeline, interactive premise approval, and cross-model consensus are not claimed by this document.

### Plan completion checklist

- [x] Current code and design system inspected.
- [x] Beautiful UI and alternative component resources reviewed against primary documentation.
- [x] Every web route family and major feature surface has a redesign destination.
- [x] Components, tokens, copy, responsive rules, and failure states specified.
- [x] Migration order, dependencies, estimated effort, rollback, and verification gates specified.
- [x] Rendered evidence addendum checked and limitations recorded.
- [x] Independent plan critique resolved or documented.
- [x] Local paths, test commands, and document consistency verified.

## 14. Rendered evidence and concept preview

Open [the local concept preview](ui-redesign-preview.html) to switch between Work, Brief, and Outputs, inspect AI options and sharing, open the mobile workflow, and try a local output edit. This is a dependency-free HTML layout sketch with example content, not the production implementation or a shadcn integration. It deliberately makes no API calls, creates no links, and generates no exports. Its workflow list and feature set are abbreviated to illustrate hierarchy; the implementation scope above remains the complete app.

Before screenshots use current frontend code with the deterministic 16-step/empty-output fixture pattern from `studio-experience.spec.ts`. API responses were intercepted, so no existing project was edited. They were captured at 1440x1000, 1280x1000, 768x1000, and 375x812. The initial login page rendered, but authenticated demo navigation did not finish; Settings fixture rendering also did not finish, so neither is used as evidence of authenticated behavior. Settings/client/presentation recommendations are based on inspected source and tests, not a completed browser walkthrough.

| Evidence | Observation |
| --- | --- |
| [Current desktop workspace](ui-redesign-evidence/before-workspace-1440.png) | Multiple navigation/control rows before the conversation; sources and all output management share a fixed sidebar |
| [Current 1280px workspace](ui-redesign-evidence/before-workspace-1280.png) | Text entry width measured 636px, versus 796px at 1440px |
| [Current tablet workspace](ui-redesign-evidence/before-workspace-768.png) | Full-width work with the same stacked configuration rows |
| [Current mobile workspace](ui-redesign-evidence/before-workspace-375.png) | At 375x812, the reading region starts around y=568 and the composer starts around y=675; only about 107px remains for visible reading in this empty-state fixture |
| [Current projects](ui-redesign-evidence/before-projects-1440.png) | Large introduction and statistics precede project discovery |
| [Proposed desktop Work](ui-redesign-evidence/concept-work-1440.png) | Two-pane structure, compact header, quiet conversation tools, readable strategy measure |
| [Proposed mobile Work](ui-redesign-evidence/concept-work-375.png) | Current step and project views remain visible; writing stays reachable; no permanent model/agent row |
| [Proposed Outputs](ui-redesign-evidence/concept-outputs-1440.png) | Full document with explicit visibility, Edit, and adjacent history/comments |

The before and concept screenshots use different content and heights on desktop. They demonstrate layout intent; do not use them to claim a measured percentage improvement or task-speed gain. Phase 0 must capture identical content/viewports for those comparisons.

The concept was checked at 375, 768, 1280, and 1440px: no page-level horizontal overflow and composer visible in every view width tested. Browser interaction checks passed for retaining a draft across project views, Escape/focus return, mobile step selection, local output edit/save, history navigation, and sharing summary. No page JavaScript errors were observed. See [the check record](ui-redesign-evidence/preview-check.json). These checks validate the sketch only; they do not satisfy the production acceptance matrix, assistive-technology review, or real-device keyboard verification.

## 15. Independent critique and resolutions

One independent read-only reviewer inspected the plan and repository. It confirmed destinations for all 10 current `page.tsx` routes and major component families, then identified the following gaps. The primary agent verified the relevant backend contracts before revising the plan.

| Finding | Resolution in this version |
| --- | --- |
| Approval history/signatures are not bound to immutable output versions | Specify status reset on edit and honest historical attribution; defer revision-bound decisions to a separate API task |
| Sharing could imply a pinned snapshot | Explain dynamic project-level links and label the summary “Currently visible through this link” |
| Export could imply unsupported selection/filtering | Read-only inclusion summary; warn about private drafts; selective export explicitly deferred |
| Replacing the status selector could remove supported capabilities | Add a full action map including withdrawal, rejected-work recovery, and used-in-deck state |
| View switching could abort or duplicate streams | Keep conversation instances under the project shell; global in-progress indicator with Stop; test view switches and resize during a request |
| Route coverage alone does not protect smaller controls | Require the Phase 0 action/permission/persistence/API/verification ledger and per-slice completion gate |
| Effort ranges differed | Align estimates to 17–29 engineering days including the separately scoped companion panel |

Planning status: complete as a reviewable proposal, with a verified layout sketch. User visual selection, implementation, production regression runs, and usability validation remain future execution work. No full automated multi-model review, product test pass, or production redesign is claimed.

