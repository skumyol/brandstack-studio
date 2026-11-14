# Workspace and AI chat implementation

The web app now uses the Beautiful UI design guidance with actual AI Elements and shadcn/ui component source. Open the running app at `http://localhost:4567`; the earlier standalone HTML sketch remains a planning artifact.

## What changed

- Work, Brief, Outputs, and Sources are separate project views. The workflow sidebar is 232px on desktop and opens in a focused dialog below 1024px. The compact project header retains sharing, deck preview, presentation, settings, and logout access.
- Both chat modes use AI Elements messages, streaming markdown, suggestions, attachment presentation, conversation scrolling, and a controlled prompt-input composition. The step chat also has copy/save/follow-up actions and expandable tool details.
- Model selection uses AI Elements' searchable command dialog with keyboard selection, catalog retry, model pricing/capabilities, and focus restoration. Agent/model configuration is grouped under AI options.
- History, destructive conversation actions, cross-project search, output reading, and export use focused dialogs or menus. Export failures appear inside the export dialog and its inclusion warning reflects existing API behavior.
- Brief editing has its own full-height surface. Output titles open readable documents, and editing has a larger writing area. Existing output status actions, reviews, comments, histories, critique, and all six export formats remain available.
- Workflow guidance and persistent helper text are shorter. Step planning is under Step details. Project statistics are under Studio overview. Settings has direct section navigation. Labels use sentence case.

## Integration choices

AI Elements source is in `apps/web/components/ai-elements`; shadcn primitives are in `components/ui`. Radix was selected for compatibility with the official AI Elements registry dependencies. This is the concrete reason for selecting the alternative primitive family described in the plan.

The prompt input deliberately keeps text, file processing, submission, retry, and Stop under the existing feature's control. It does not independently reset a draft. Conversations stay mounted across project view changes. A response running outside its current view has an accessible indicator, Return action, and Stop. Pagination and conversation scrolling share the same scroll element so loading earlier messages preserves the reading anchor.

The existing API, provider routing, SSE parser, project/thread identity guards, and client review contracts remain the integration boundaries. Review links still show dynamically eligible project outputs, and exports retain their existing inclusion behavior. The UI does not claim immutable version-bound approval or selective export capabilities.

Origins, adaptations, and licenses are documented in [the AI Elements notice](../apps/web/components/ai-elements/NOTICE.md). The new dependencies are locked in the web app's pnpm lockfile. `DESIGN.md` and `CLAUDE.md` describe the implemented layout.

## Verification

Commands run from `apps/web`:

```sh
pnpm exec tsc --noEmit
pnpm build
pnpm exec playwright test --reporter=dot --workers=3
```

The browser suite includes real API authentication, project creation, client comments and signed decisions, viewer restrictions, and team access, alongside deterministic UI fixtures. New regression cases cover preserving and stopping a response across views without duplicate requests, keyboard model selection, IME Enter, draft retention, output reading/focus return, and mobile workflow focus return.

Result: **170 browser tests passed**, TypeScript passed, and the production build passed. A final activity-cleanup adjustment was also checked with the focused cancellation/IME tests and a fresh build.

Rendered checks used deterministic project/strategy fixtures at 375, 768, 1280, and 1440px. Work had a visible composer and no page-level horizontal overflow at those widths. Brief, Outputs, and Sources also had no horizontal overflow in the checked 375px and 1440px layouts. No page JavaScript errors were observed.

- [Implemented desktop chat](ui-redesign-evidence/implemented-1440.png)
- [Implemented mobile chat](ui-redesign-evidence/implemented-375.png)
- [Implemented mobile outputs](ui-redesign-evidence/implemented-outputs-375.png)
- [Implemented mobile brief](ui-redesign-evidence/implemented-brief-375.png)

This delivery implements the shared component foundation and primary workspace/chat redesign, plus collection and settings hierarchy improvements. The broader roadmap remains a reference for further work such as richer template builders and additional client/presentation/host-specific design changes. Browser resizing does not substitute for real-device keyboard or assistive-technology verification. No deployment was performed.
