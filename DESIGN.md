# BrandStack Studio design system

BrandStack is a working environment for brand strategists. The interface should feel considered, legible, and calm, with enough structure to carry a project from brief to client handover.

## Direction

BrandStack is an independent brand. Use the Marc & Chantal reference for typographic character, legibility, whitespace, fine rules, and editorial restraint. Do not reproduce its distinctive banners, orange/pink orbs, signature roundel, imagery, or page composition. The public opening is an original text-led introduction to BrandStack's product, with a black Charter wordmark and an orange paper-stack symbol. Authentication uses white surfaces and open form/story columns without decorative banners. Current reference measurements and the subsequent user correction are documented in `docs/marc-chantal-live-reference-2026-11-16.md`.

## Foundations

- Canvas and surfaces: `#FFFFFF`; selected/quiet surface: `#F3F3F3`; editorial bands and secondary surfaces: `#EEEEEE`. Neutral gray replaces the earlier peach panels.
- Ink: `#000000`; secondary text: `#555555`; quiet rules: `#EEEEEE`; control boundaries: `#767676`.
- Brand orange: `#EB6100`; pink `#FFB5EF` is reserved for text selection. Use orange sparingly for the stack symbol, large editorial emphasis, and decorative markers. Rust `#973E00` remains the accessible small-text/focus accent. Primary workspace controls are black with white text. Avoid orange/pink gradient artwork.
- Editorial typography: self-hosted Bitstream Charter, with Georgia fallback. It is a documented substitute for the live site's Charter ITC Std. Use regular-weight page titles, document headings, introductions, and designed empty states; retain actual bold and italic font faces for emphasized text. Public introductions are 36/42px, section titles 22/28px, and italic introductions 22/32px, with normal tracking. Page titles are 26–32px; output titles 28–36px; document sections 20–24px. Keep the workspace project header compact.
- Functional typography: self-hosted Merriweather Sans, with Arial/Helvetica fallback, using complete normal and italic variable fonts. Main content 14–16px; supporting labels at least 12px. Mobile inputs use 16px to avoid browser zoom. Font sources and licenses are recorded in `apps/web/app/fonts/README.md` and `apps/web/licenses/`.
- Spacing: 4px base. Prefer 8, 12, 16, 24, 32, 40, 48px.
- Corners: 2px for controls, 4px for surfaces and dialogs. Progress indicators and status badges may be round.
- Shadows: none on normal cards or project rows; reserve shadows for floating overlays. Active project views use an orange underline; selected workflow steps use a neutral gray surface and rust marker.

## Components

`studio-button`, `studio-button-secondary`, `input`, `label`, `studio-card`, and `display-title` are defined in `apps/web/app/globals.css`. Tailwind 4 theme colors are CSS-first in that file. Labels use sentence case.

Shared interactive primitives live in `apps/web/components/ui`, using shadcn/ui and Radix. Chat compositions live in `components/ai-elements`, using the official AI Elements conversation, message, suggestions, attachment, and model-selection source. The prompt input is adapted to retain BrandStack's controlled drafts, upload processing, and SSE transport. See `components/ai-elements/NOTICE.md` for origins and adaptations.

Keep legacy `text-muted` as secondary text. Use `bg-stonepanel` for quiet surfaces and `text-muted-foreground` in generated controls. Do not redefine `muted` as a surface or replace the studio palette with a starter theme.

Use descriptive action labels. Every field needs an accessible name. Use visible focus rings, readable disabled states, and immediate pending feedback. Keep form drafts after failures and prevent duplicate submissions.

## Layout

The public entry introduces the actual product with a large Charter headline, an italic orange second line, explanatory copy, and immediate account links. Keep the account actions directly below the supporting copy. A single supporting sentence identifies hotel, retail, and place branding; do not split it into a “Made for” label and unrelated columns. Desktop content uses 7.5% side margins, bounded at 1440px. The white public header is 80px high (72px on mobile). Log in and Menu use the same 14px functional type and 44px targets. A right-side navigation panel is bounded at 420px, with a visible heading, 52px link rows, and current-page state. Radix provides focus trapping, Escape dismissal, and focus return. Authentication uses open story/form columns on white; put the form first on mobile. There is no decorative hero banner or animation.

The project collection uses the same 85% container, bounded at 1440px, and fits the viewport. Use a single compact list with shared column labels, 64px desktop rows, and 88px mobile rows. Each row identifies the project, client/market, current focus, and progress. Size pagination to the available height; keep search, filters, and page controls visible. Reset pagination when searching, filtering, or sorting. New project and My work open in focused dialogs, with overdue work flagged on its trigger. Studio totals belong in a popover. Search and filter controls remain available when the result set is empty.

The desktop workspace has a 256px workflow sidebar and a flexible main surface. Work, Brief, Outputs, and Sources have separate views. Use one 48px conversation toolbar for thinking modes, the selected step, and conversation controls. Show the step name once in the toolbar; avoid stacked title bars. Below 1024px, workflow opens in a focused dialog. Keep conversation instances mounted when changing views; ongoing responses expose a reachable Stop action outside Work. Switching thinking modes moves keyboard focus to the newly visible mode control. Keep the composer and workflow completion controls reachable while their content scrolls. Use dynamic viewport height on mobile.

Keep Add step and Edit workflow visible in the workflow header. Default step rows are 32px on desktop with quiet selection and status indicators, and at least 44px for touch. Keep step details collapsed and completion in a compact fixed footer; secondary step actions belong in a menu. Create and reorder steps in a focused workflow editor with inline drag handles and move up/down buttons. Save changes immediately, restore the saved order after failures, preserve failed creation drafts, and return focus to the editor's trigger on close. Reusable workflow templates use named step rows with the same ordering controls.

AI options belong in a popover, conversation management in a menu/history dialog, and detailed tool traces in a disclosure. Chat uses a readable 16px markdown surface, quiet user messages, short suggestions, visible attachment removal, and a sticky composer. Open outputs as full reading documents and exports in a focused dialog, with failures visible inside that dialog.

## Interaction and recovery

Separate loading, empty, and failed states. Provide retry or a clear next action for failures. Optional statistics must never block the project collection. Preserve drafts when changing thinking modes and while saving. AI text must stream reliably across arbitrary network boundaries, and Stop must work before response headers arrive.

Model selection is a searchable AI Elements dialog constrained to the viewport. Search receives focus on open; arrow keys and Enter select a model; Escape and selection return focus to the trigger. Honor reduced-motion preferences. Never reset a prompt independently of the send lifecycle, and never submit on IME composition Enter.

Textareas wrap long references without horizontal scrollbars. Conversation inputs start at 56px and grow with their draft up to 160px, then scroll vertically. Recalculate their height when drafts change, hidden conversations reopen, or the available width changes. Keep composer tools on one row on small screens; use concise visible labels and preserve full accessible names. Align the composer and conversation reading edges.

## Client work and deliverables

A client review is a reading experience: a contents list, clear direction titles, readable Markdown, visible review status, and feedback history. Keep comment drafts per direction and use focused native dialogs for signed decisions. Optional feedback failures must not hide the work.

Presenters rehearse before starting a live session. Show connection state, client activity, and explicit session-ending feedback. Guided presentations need keyboard navigation, honest loading/empty states, and narration that stops on slide changes. Review links need a clear role, expiry, and confirmed revocation.

Exports use the same restrained typography and palette. Preserve complete source text through continuation slides, keep headings with their explanations, and inspect actual rendered files. Use native editable headings, lists, and tables where supported.

The studio needs the other half of a client review: an inbox showing the original message, linked direction, sender, decision, and follow-up state. Keep addressed items in history and distinguish client signers from studio reviewers. Show which outputs are public before generating a link. New revisions must not inherit approval of older content.

Branding settings preview the selected studio’s logo, colors, and welcome message. Logo requests apply only to the submitted organization and preserve independent text/color drafts. Keep failed upload selections retryable and require confirmation before removing the identity.

## Verification

Review rendered layouts at 375px, 768px, and 1440px. Check overflow, reachable controls, form validation, keyboard focus, and failure recovery. Browser regression coverage lives in `apps/web/e2e/`. Generated export fidelity and client-facing flows require their own end-to-end verification; appearance alone does not prove completion.

## Alignment and menus

Use the same outer container for Projects, Settings, and the shared navigation. Keep document reading widths bounded within workspace surfaces. Project headers are 64px high; actions have consistent 44px targets, with icon-only sharing and preview on phones. Long project names may occupy two lines on phones. Keep the workspace view switch available in the phone project-actions menu.

Settings offers only destinations that exist for the selected organization. Desktop section links show the selected location; phones use a labeled section picker. All targets clear the sticky navigation. Keep a requested destination aligned while asynchronous content loads; stop following it as soon as the user scrolls or interacts. Dialog headings align left with their fields and reserve room for the close control. Embedded project panels have visible headings above their tabs.

Project-intelligence tabs form a consistent two-column layout, use unique per-instance identifiers, and support keyboard selection. Return focus to the project-panel trigger on close. Dropdown menus and popovers must stay within the viewport; menu items are at least 44px high on phones and touch devices.
