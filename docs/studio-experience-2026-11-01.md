# Studio experience implementation, 1 November 2026

Latest follow-up: [studio handoff, privacy, branding, and first-use AI](studio-handoff-2026-11-01.md). Earlier verification counts below describe the preceding pass.

Status: studio and client experience redesign implemented in the original worktree. The second-stage implementation and final verification are recorded in [the client experience report](client-experience-2026-11-01.md). The overall studio-sale readiness goal remains active pending native InDesign validation and reconciliation of existing routing-policy expectations.

## Design judgment

The previous UI had weak hierarchy, 9–11px functional labels, uniformly rounded translucent surfaces, and large gaps in failure recovery. It felt like a functional scaffold. The new direction uses warm paper, deep green ink, editorial serif introductions, larger functional type, restrained surface borders, and explicit workspace hierarchy. The current design source of truth is [DESIGN.md](../DESIGN.md).

The project collection now supports search by name, client, and market; persistent filter/sort controls; scannable current-focus and progress information; a deliberate empty state; and a recoverable creation form. Authentication uses a shared editorial introduction with accessible blank credentials. Settings now exposes organization creation, separate branding drafts, and reliable provider-key feedback.

Workspace panels adapt at 375, 768, and 1440px. Workflow steps scroll independently from completion actions. The composer stays reachable. Mode changes preserve drafts and workflow chat initializes only when first opened. Existing projects start at the active step. Brainstorm prompts fill and focus the composer. Model selection floats within the viewport, restores focus, and handles failed or empty catalogs. Deck preview uses a native modal and protects local edits before closing. Completed-step conversations load when expanded.

## Reliability work applied

The twelve fixes previously prepared in [the October audit](qa-audit-2026-10-29.md) are now applied to the authoritative source. The prepared patch passed `git apply --check` before application. It was extended for the visual design and new interaction findings. The old patch is retained as a historical artifact and should not be applied again.

These include brief/output save races, incorrect AI replacement ranges, recoverable missing-project errors, optional statistics failures, persistent empty filters, creation failures/duplicate requests, lazy chat initialization, accessible authentication, truthful logout failure handling, branding isolation, and provider operations.

Additional streaming findings were reproduced and fixed:

- SSE event names were reset at network chunk boundaries, losing text when `event:` and `data:` arrived separately. Event state now survives chunks.
- Stop could not abort requests before response headers arrived. The controller is now available during that wait.
- The output-event heartbeat coincided with the proxy's default 30-second timeout. Heartbeats now occur every 15 seconds; the frontend proxy allows 330 seconds for long AI requests.
- The production proxy compressed SSE and buffered events. A direct/gzip/identity comparison showed immediate direct and identity events, while proxied gzip received no decoded event. SSE endpoints now send `Cache-Control: no-cache, no-transform` and `X-Accel-Buffering: no`.

## Verified evidence

| Check | Result | Scope |
| --- | --- | --- |
| Production `pnpm build` | Passed | All current frontend routes compiled and type checked |
| Standalone TypeScript | Passed | Frontend implementation and browser tests |
| Production browser suite | 67 passed in 29.1s | 12 existing real API flows, 43 October regressions, 12 new studio experience cases |
| Backend API/team/collaboration tests | 72 passed | `test_api.py`, `test_phase14.py`, `test_phase16.py` |
| Backend feature tests | 28 passed | `test_new_features.py`, including mock AI streaming |
| SSE response regression contracts | 4 passed | Normal, brainstorm, multimodal, and resume streams prevent transformation |
| Real SSE through production proxy | Passed | Initial event at 0.0s, ping at 15.0s, ping at 30.0s using the normal gzip-capable HTTP client |
| Whitespace/diff check | Passed | `git diff --check` |

The production frontend ran on port 4568, proxying to a dedicated API on port 9877 with a temporary SQLite database. Only that dedicated test API had rate limiting disabled. The existing API on port 9876 kept its configuration. Build/browser execution required local networking outside the sandbox; initial restricted attempts failed due to port permissions, then passed with approved execution.

New browser coverage is in `apps/web/e2e/studio-experience.spec.ts`. It verifies project search/recovery, reachable responsive panels, split SSE chunks in both modes, cancellation before headers, organization creation, model catalog failure/retry/focus, active-step selection, deck failure/closing protection, and completed-step history.

## Visual evidence

Screenshots are local ignored artifacts under `.playwright-mcp/`:

- `before-projects.png`: previous dashboard composition after initial foundation token change.
- `studio-dashboard-desktop.png`: rendered project collection with real development data.
- `studio-workspace-desktop.png`: three-panel workspace; workflow footer scrolling was further improved after this capture.
- `studio-workspace-mobile.png`: final mobile workspace composition.
- `studio-login-before.png`, `studio-login-production.png`: authentication before/after.
- `studio-settings-desktop.png`: final settings composition.

## Second-stage completion audit

The public entry page, client review/signatures, sharing, guided/live presentations, source files, attachment failure recovery, workflow editing, and actual export contents/layout have now been reviewed and improved. Final verification reached 94 passing browser tests and 102 passing targeted backend tests. See [the client experience report](client-experience-2026-11-01.md) for changes, evidence, and precise limitations.

Remaining release validation:

1. Open the generated IDML and execute the UXP script in a licensed native InDesign environment. Structural checks cannot prove native application compatibility.
2. Establish the intended auto-routing policy before reconciling five pre-existing backend expectations and contradictory provider-default documentation. This redesign preserves current production routing.
3. Exercise the chosen real AI provider and deployment transport in the eventual release environment; the local regressions use mocked AI responses and real local transport checks.

No deployment, push, or commit was performed. Existing SQLite WAL/checkpoint artifacts were preserved. The development preview remains on port 4567.
