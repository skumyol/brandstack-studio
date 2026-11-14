# BrandStack Studio design system

BrandStack is a working environment for brand strategists. The interface should feel considered, legible, and calm, with enough structure to carry a project from brief to client handover.

## Direction

Warm paper, deep green ink, editorial serif headings, and precise functional controls. Use contrast and spacing to establish hierarchy. Avoid decorative gradients, oversized pills, frosted surfaces, and competing accent colors.

## Foundations

- Paper: `#F7F7F2`; panels: `#EEEFE8`; white for work surfaces.
- Ink: `#202D28`; secondary text: `#666D65`; rules: `#DCDFD5`; accent: `#365B47`.
- Display typography: Georgia, with Times New Roman fallback. Use on page introductions and designed empty states, not form labels or data.
- Functional typography: Arial, Helvetica, sans-serif. Main content 14–16px; supporting labels at least 12px. Mobile inputs use 16px to avoid browser zoom.
- Spacing: 4px base. Prefer 8, 12, 16, 24, 32, 40, 48px.
- Corners: 6px for controls, 8px for surfaces. Progress indicators and status badges may be round.
- Shadows: subtle surface separation only. Floating menus can use a stronger shadow.

## Components

`studio-button`, `studio-button-secondary`, `input`, `label`, `studio-card`, and `display-title` are defined in `apps/web/app/globals.css`. Tailwind 4 theme colors are CSS-first in that file. Labels use sentence case.

Shared interactive primitives live in `apps/web/components/ui`, using shadcn/ui and Radix. Chat compositions live in `components/ai-elements`, using the official AI Elements conversation, message, suggestions, attachment, and model-selection source. The prompt input is adapted to retain BrandStack's controlled drafts, upload processing, and SSE transport. See `components/ai-elements/NOTICE.md` for origins and adaptations.

Keep legacy `text-muted` as secondary text. Use `bg-stonepanel` for quiet surfaces and `text-muted-foreground` in generated controls. Do not redefine `muted` as a surface or replace the studio palette with a starter theme.

Use descriptive action labels. Every field needs an accessible name. Use visible focus rings, readable disabled states, and immediate pending feedback. Keep form drafts after failures and prevent duplicate submissions.

## Layout

The project collection has a bounded reading width of 1240px. Each row identifies the project, client/market, current focus, and progress. Search and filter controls remain available when the result set is empty.

The desktop workspace has a 232px workflow sidebar and a flexible main surface. Work, Brief, Outputs, and Sources have separate views. Below 1024px, workflow opens in a focused dialog. Keep conversation instances mounted when changing views; ongoing responses expose a reachable Stop action outside Work. Keep the composer and workflow completion controls reachable while their content scrolls. Use dynamic viewport height on mobile.

AI options belong in a popover, conversation management in a menu/history dialog, and detailed tool traces in a disclosure. Chat uses a readable 16px markdown surface, quiet user messages, short suggestions, visible attachment removal, and a sticky composer. Open outputs as full reading documents and exports in a focused dialog, with failures visible inside that dialog.

## Interaction and recovery

Separate loading, empty, and failed states. Provide retry or a clear next action for failures. Optional statistics must never block the project collection. Preserve drafts when changing thinking modes and while saving. AI text must stream reliably across arbitrary network boundaries, and Stop must work before response headers arrive.

Model selection is a searchable AI Elements dialog constrained to the viewport. Search receives focus on open; arrow keys and Enter select a model; Escape and selection return focus to the trigger. Honor reduced-motion preferences. Never reset a prompt independently of the send lifecycle, and never submit on IME composition Enter.

## Client work and deliverables

A client review is a reading experience: a contents list, clear direction titles, readable Markdown, visible review status, and feedback history. Keep comment drafts per direction and use focused native dialogs for signed decisions. Optional feedback failures must not hide the work.

Presenters rehearse before starting a live session. Show connection state, client activity, and explicit session-ending feedback. Guided presentations need keyboard navigation, honest loading/empty states, and narration that stops on slide changes. Review links need a clear role, expiry, and confirmed revocation.

Exports use the same restrained typography and palette. Preserve complete source text through continuation slides, keep headings with their explanations, and inspect actual rendered files. Use native editable headings, lists, and tables where supported.

The studio needs the other half of a client review: an inbox showing the original message, linked direction, sender, decision, and follow-up state. Keep addressed items in history and distinguish client signers from studio reviewers. Show which outputs are public before generating a link. New revisions must not inherit approval of older content.

Branding settings preview the selected studio’s logo, colors, and welcome message. Logo requests apply only to the submitted organization and preserve independent text/color drafts. Keep failed upload selections retryable and require confirmation before removing the identity.

## Verification

Review rendered layouts at 375px, 768px, and 1440px. Check overflow, reachable controls, form validation, keyboard focus, and failure recovery. Browser regression coverage lives in `apps/web/e2e/`. Generated export fidelity and client-facing flows require their own end-to-end verification; appearance alone does not prove completion.
