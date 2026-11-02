# Client experience and export verification — 1 November 2026

Latest follow-up: [studio handoff, privacy, branding, and first-use AI](studio-handoff-2026-11-01.md). Earlier verification counts below describe the preceding pass.

The studio redesign now extends through public entry, client review, sharing, guided/live presentations, source files, and generated deliverables. The broad sale-readiness goal remains active: native InDesign verification and the existing routing-policy discrepancy remain unresolved. No commit, push, or deployment was performed.

## Client review and sharing

The public review is a designed reading experience with studio branding, a contents list, readable Markdown, clear decision states, and feedback history. Optional feedback failures cannot hide the shared work. Each direction retains its own comment draft, including new text typed during a pending submission. Failed signatures retain the entered name and explanation. Native dialogs support initial focus, Escape, and focus restoration; pending decisions cannot close or submit twice.

The workspace now exposes review-link management and presentation entry. Links have viewer/commenter roles, optional recipient email, expiry, copy/open controls, and confirmed revocation. The recipient field labels the link; creating it does not send email. Backend role/expiry validation is explicit. SQLite timestamps are normalized before expiry comparisons, and HTTP/WebSocket access uses the same expiry rule. Revoking access disconnects connected live clients immediately.

A signed approval or change request records both the approval record and the feedback-history item. Private draft outputs cannot be signed or included in public presentation/Q&A context. Presentation content is reconciled with currently shared outputs; withdrawn directions are removed. Opening a presentation no longer makes an external narration-generation request.

## Presentations

The presenter rehearses before explicitly starting a live session. A persistent socket carries slide navigation and client activity. Late joiners receive the current slide; ended sessions, disconnected/reconnecting connections, revoked access, and question failures have visible states. Question drafts survive failures. Guided presentations distinguish loading, empty, and failed data, support keyboard navigation, and stop obsolete narration when slides change.

The real production-browser check used two isolated browser contexts and the real API/WebSockets. It verified synchronized navigation, a raised hand reaching the presenter, session ending reaching the client, a comment, signed approval and history, private draft exclusion, and active-access revocation. Neither browser emitted a page error. This check did not call a paid AI provider.

## Working reliability

Source materials have separate loading/error/retry states. Batch uploads keep every successful file and continue after a failed file, reporting each failed filename. Removal requires confirmation and remains retryable after failure. A real browser upload/removal flow ran against the API.

Chat now ignores obsolete step/thread history responses and prevents history loads from replacing a submitted conversation. History failures have an explicit retry before sending. Both thinking modes keep text and attachments after failed sends and remove submitted attachments only after a completed response. Conversation controls support keyboard access. Brainstorm clearing requires confirmation; a failed clear retains the conversation. Workflow reordering supports keyboard input, restores the order after failure, and prevents concurrent edits while a mutation is pending.

## Exports

Exports paginate complete strategy content instead of silently truncating it. Long paragraphs, uninterrupted strings, and CJK text retain every source character. Headings stay with the beginning of their explanation. Template/style settings apply to the deck formats, while the UI explains that Word/Markdown contain the full strategy. Unicode project names use safe download headers.

Word uses editable headings, lists, tables, inline emphasis/links, project headers, and working page fields. PowerPoint uses editable text, continuation slides, consistent spacing/type/color, and complete source notes. Every page of a two-page representative DOCX and every slide of a ten-slide PPTX was rendered through LibreOffice in a Fedora container and visually inspected. This caught and corrected default blue Word theme styling, missing page fields, and orphaned slide headings. These are representative layout checks, not a guarantee for arbitrary fonts/content or native Microsoft Office rendering.

IDML now has package wrappers, referenced parts, unique object identifiers, text-frame path geometry, styles/resources, XML escaping, and resolvable story references. The UXP script imports InDesign correctly, uses explicit point units and page origin, validates color, and shrinks overflowing text. Implementation references: [Adobe UXP script setup](https://developer.adobe.com/indesign/uxp/scripts/getting-started/), [Adobe document scripting recipe](https://developer.adobe.com/indesign/uxp/resources/recipes/document-changes/), and the [Adobe-authored IDML specification, mirrored PDF](https://raw.githubusercontent.com/jorisros/IDMLlib/master/docs/idml-specification.pdf). Native InDesign is unavailable here, so opening IDML and executing the script in InDesign remain required before promising these formats commercially.

## Final verification

| Check | Result |
| --- | --- |
| Fresh production build | Passed for all frontend routes |
| Original/copied frontend comparison | All 40 application/config files identical |
| TypeScript and `git diff --check` | Passed |
| Complete production browser suite | **94 passed in 45.8s** |
| Targeted backend: client review, exports, streams, core API, teams, uploads | **102 passed in 47.43s** |
| Real studio/client production session | Passed eight interaction groups, zero page errors |
| Real long-strategy exports and Unicode downloads | Passed DOCX/PPTX/IDML, full deck source retained |
| Real source upload/removal | Passed |
| Rendered representative DOCX/PPTX | Two pages and ten slides inspected |
| IDML package cross-references and long-deck objects | Passed structural regressions |
| Generated UXP JavaScript syntax | Passed `node --check` |
| Full backend suite before final layout-only export adjustment | 268 passed, 5 failed, 7 deselected |

The five full-suite failures are unchanged expectations in `tests/test_model_routing.py`: four require category-specific first providers, while the current implementation prefers OpenRouter; one expects the older OpenRouter model. `model_routing.py` is unchanged by this work. Existing documentation also describes differing defaults. Production routing and those expectations were preserved because the intended product policy is not established by a UI redesign.

The final browser build ran on port 4568 against a dedicated API on port 9877, using a temporary database. Rate limiting was disabled only for that dedicated API. The normal development preview remains on port 4567 with its normal API/configuration on port 9876. Existing SQLite WAL/checkpoint files were preserved.

Browser coverage: `apps/web/e2e/client-experience.spec.ts`, `source-materials.spec.ts`, and the expanded `studio-experience.spec.ts`, alongside the October regressions. Backend coverage: `test_client_review_experience.py`, `test_export_experience.py`, and `test_stream_transport.py`.

Local ignored visual evidence includes `.playwright-mcp/presenter-production.png`, `live-client-production.png`, `client-review-production.png`, and `apps/web/.playwright-mcp/client-review-{375,768,1440}-after.png`. Representative export renderings are under `/private/tmp/brandstack-export-review/`.
