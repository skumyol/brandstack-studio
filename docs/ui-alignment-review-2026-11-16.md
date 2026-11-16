# UI alignment and navigation fixes

Completed 16 November 2026. The pass retains BrandStack’s independent identity, Charter/Merriweather Sans typography, and restrained palette. It covers entry, login, registration, Projects, Settings, classic workspace, chat-first workspace, client review, and their open controls.

## Changes

| Area | Result |
| --- | --- |
| Entry | Account actions sit directly below the copy. The fragmented “Made for” grid is a single supporting sentence. Primary and secondary actions use consistent functional type. |
| Public header | Log in and Menu share a baseline, type size, and 44px targets. Sign-in offers Register in the header, which also fits 320px. |
| Public drawer | Visible title, bounded width, clear link rows, current-page indication, keyboard dismissal, and focus return. |
| Shared navigation | Containers align across Projects and Settings; compact phone navigation fits without wrapping. Project actions share a 44px target size and project names can use two lines. |
| Phone project menu | Classic/chat-first switching is available instead of disappearing below the desktop breakpoint. |
| Settings | Desktop links and a phone section picker follow actual section order. Organization-only destinations appear only when those sections exist. Headings clear the sticky menu. |
| Delayed settings content | A requested heading stays aligned as studio sections load. Explicit scrolling or interaction cancels following, so users retain control of the page. A separate manual wheel check confirmed this cancellation. |
| Project panel | Visible phone-dialog header, evenly aligned tabs, arrow-key navigation, unique instance IDs, and focus return to the trigger. |
| Dialogs and overlays | Form headings align left and reserve close-button space. Workflow controls clear the close button; sharing titles scale down on phones. Menus/popovers are bounded to the viewport and menu rows support touch. |
| Narrow workspace | All four project views remain reachable at 320px. Attachment, save, clear, and send controls fit in one composer row. |

## Verification

- Before/after visual fixtures: 43 states each across 375px, 768px, and 1440px. No page errors or document horizontal overflow. Additional sharing/AI-options checks cover 320px, 375px, and 1440px.
- The wider browser run passed 212 tests (all existing spec files except the separate `app.spec.ts` suite). This includes the existing PDF download, client-review, sharing, settings, workflow, and project-intelligence checks.
- Final narrower-screen changes passed their focused checks. A delayed-content regression exposed a real scroll shift, reproduced with a gated organization response; after fixing it, the final eight alignment cases passed three consecutive runs (24 passes).
- TypeScript and `git diff --check`: passed.
- Final optimized production build: passed, including type checking and static-page generation.

The visual fixtures use deterministic API responses; existing browser specs include local-API smoke flows. These checks do not claim manual assistive-technology or physical-device testing. Unrelated API and intelligence feature work remains preserved.

## Evidence

Before/after screenshots, measured control bounds, and the initial findings are stored at:

`/Users/skumyol/.pstack/projects/brandstack-studio-repo/designs/ui-alignment-2026-11-16/`

Useful pairs: `home-1440.png`, `public-menu-375.png`, `settings-1440.png`, `settings-anchor-375.png`, `project-menu-375.png`, `project-panel-375.png`, `new-project-375.png`, and `workspace-375.png` under `before/` and `after/`. Additional `after/login-320.png`, `after/composer-320.png`, and `after/sharing-320.png` show the narrow-screen corrections.

Implementation: `PublicHeader`, `SettingsNavigation`, `TopNav`, shared dialog/dropdown/popover primitives, project/workspace navigation, `IntelligencePanel`, sharing/workflow header styles, and `app/globals.css`. `DESIGN.md` records the updated rules.
