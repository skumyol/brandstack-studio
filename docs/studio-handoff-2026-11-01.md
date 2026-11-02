# Studio handoff and branding — 1 November 2026

This pass closes the gap between client review and studio follow-up, adds a usable branding setup, and makes the new-account preview honest. It builds on the [core studio redesign](studio-experience-2026-11-01.md) and [client/export verification](client-experience-2026-11-01.md). The overall readiness goal remains active; the release limitations below still apply.

## Follow-up the studio can act on

The output library now has a client-feedback inbox. It shows each message or decision with its direction, sender, date, and follow-up status. The studio can mark an item addressed or reopen it without deleting the original client message. Items can be filtered by work to address, addressed items, or all feedback. A linked output opens in the editor.

New comments, signed decisions, and follow-up updates refresh through the existing SSE connection. Reconnecting refreshes missed feedback. Loading and mutation failures have separate recovery controls. A feedback failure never hides the saved output library. Mobile layouts were inspected at 375px and 768px.

Signed client approvals now display the client signer in studio history, separately from studio reviewers. The general comment endpoint cannot fabricate unsigned approval/change-request events, accept blank comments, or comment on a withdrawn draft.

## Deliberate publication and approval

The sharing dialog lists the exact client-visible outputs and explains when a link will open an empty review. Output cards distinguish studio-only work from work visible in client review. Shared-output editors explain what saving a revision does.

A changed title or written direction returns reviewed, approved, deck, or rejected work to a private draft. The studio must submit that revision again. A no-change save preserves approval. A presenter explicitly applying a live revision shares it for review while clearing approval of the previous text. Approval history remains available.

Generated workflow summaries now start as private drafts. They can contain internal reasoning and brief details, so completing a step must not publish them automatically. A startup correction also returns legacy automatic summaries without a recorded studio submission/approval to private drafts; recorded studio reviews and approved summaries remain intact. Direct studio status changes now create review records.

The local audit found one legacy automatic summary needing this correction. Its status changed from reviewed to draft; its title, content, and version were compared against the backup and verified unchanged. The pre-correction SQLite backup is `/private/tmp/brandstack-before-summary-privacy.db`, created with mode 0600. No output was deleted.

## Branding that can be previewed

Settings now previews the selected studio's colors, welcome message, and logo. It supports SVG, PNG, JPEG, WebP, and GIF uploads up to 2 MB, previewing the selection before upload and keeping it available after failures. Logo uploads and color/text saves are independent, serialized operations. A late logo response updates the submitted studio even if the user switches organizations. Logo removal requires confirmation and preserves the other branding settings.

The logo API validates readable image contents, uses the configured upload directory, and supplies an appropriate extension. SVGs must be self-contained and cannot contain scripts or external resource references. Pillow, already present through PowerPoint support, is now an explicit dependency; the lock update changed dependency metadata without changing resolved versions.

The real browser flow uploaded an SVG from Settings, saved independent color/text drafts, created an organization project, loaded the logo in an actual client review, and removed the logo while retaining the welcome text. Its client image had a nonzero natural width, proving the storage/static-file route worked.

## An honest first-use AI experience

Accounts without saved provider keys now see an explicit Preview mode notice. Example responses are labeled as preview responses and use product-appropriate sample copy. Provider settings opens in a new tab so the composer draft stays open; returning refreshes connection state. Connection-check failures offer a retry instead of claiming a successful connection or incorrectly declaring preview mode.

The real graph stream emits resolved provider metadata so a response is correctly labeled even while the connection check is loading. A real new-account browser test verified Auto resolving to the sample provider, a streamed sample, its preview label, and a stored assistant message with provider `mock`. It did not call a paid AI provider. Added API tests exercise all three graph stream entry points with Auto and no saved keys.

These tests also exposed a stream generator retaining a project ORM instance past request-session cleanup. Stream configuration now uses the already authorized project ID instead of reading the detached object.

## Browser focus correction

The first full WebKit run passed 112 of 113 checks and exposed a real difference in focus behavior: closing a signature dialog with Escape did not return focus to its decision button. Dialogs now retain their explicit trigger instead of relying on whichever element happened to be active before a click. Sharing and deck preview use the same explicit return path. When an approval succeeds and its button becomes disabled, focus returns to the direction’s reading control. Four targeted focus cases passed in both Chromium and WebKit before the full regression reruns.

## Studio team and agency access

A production audit found that an organization viewer could change studio work, publish client links, and see editing controls. Project access is now enforced at the API boundary across briefing, editing, AI generation, uploads, workflow state, approvals, sharing, and presentations. A viewer reads a separate read-only workspace instead of the editing interface.

Owners and admins now manage the studio team in Settings. They can invite existing accounts, choose member or viewer access, promote viewers to editors, and confirm removals. The last owner is protected. Removing a teammate immediately removes project access for reads and writes.

The new coverage also found that chat history pages arrived in reverse order. Pages now start with the newest messages and prepend earlier history in reading order. Loading earlier history keeps the reading position in both browsers.

Finally, workflow customization needed a second fix: removed steps were recreated on the next project load by automatic workflow initialization. Removals now stay removed.

## Release limitations

- Native InDesign remains unavailable locally. IDML package structure and UXP syntax have regression coverage, but opening/executing the generated deliverables in InDesign is still unverified.
- Five existing model-routing tests disagree with current production routing. A policy question is pending: preserve OpenRouter-first routing or restore category-specific priorities. Provider priorities and default models have not been changed by this pass.
- Tests cover real local transport and explicit preview responses. A chosen paid provider and the eventual deployment environment still need release-environment verification.
- Organization membership administration and the distinction between internal/exported deliverables need a further product audit before promising a complete multi-seat agency workflow.

No commit, push, or deployment was performed. The normal development preview remains on port 4567 with its normal API on port 9876. Production checks use a copied frontend on port 4568 and a dedicated API/database on port 9877; only that test API has rate limiting disabled.

## Verification evidence

The production build passed for every frontend route. All 45 application/config files in the production test copy matched the authoritative worktree by hash. TypeScript and `git diff --check` passed.

The full backend suite finished with **325 passed, five failed, seven deselected**. All five failures are the unchanged model-routing expectations listed above. Paid-provider integration tests are deselected by the repository configuration. The added coverage includes real graph streams identifying preview responses, the idempotent legacy-summary correction, private revisions, live revision approval invalidation, signer identity, feedback persistence/events, logo validation/storage/removal, and the full agency permissions boundary.

The final production browser suites passed **125 tests in 59.3 seconds on Chromium** and **125 tests in 1.4 minutes on WebKit**. The earlier WebKit chat-history failure was traced to asynchronous scroll restoration racing the DOM update; scroll position is now preserved with a pre-paint layout effect, verified in both engines.

New browser coverage is in `apps/web/e2e/studio-permissions.spec.ts`, `studio-team.spec.ts`, `studio-feedback.spec.ts`, `studio-branding.spec.ts`, `studio-ai-connection.spec.ts`, and the expanded client/studio experience suites. The real browser scenarios cover the full client-comment → studio-follow-up → signed-approval → private-revision → re-submission cycle, organization logo display in a real client review, a real preview-provider graph stream, agency viewer restrictions, team member promotion and removal, and long-conversation pagination. Local transport and graph persistence are exercised; no paid AI model was called by these scenarios.

Local ignored visual artifacts include `apps/web/.playwright-mcp/studio-feedback-{375,768}.png`, `studio-feedback-production.png`, `studio-branding-preview.png`, `studio-branding-mobile.png`, `studio-preview-mode-production.png`, `studio-reader-mobile.png`, `studio-reader-production.png`, and `studio-team-mobile.png`.
