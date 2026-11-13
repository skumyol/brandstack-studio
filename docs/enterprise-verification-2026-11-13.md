# Enterprise workflow verification — 13 November 2026

OpenRouter is the default for Auto and first in the fallback order. DeepSeek
V4 Pro 0813 handles substantive text work. Qwen 3.8 Flash handles images and
is available for bilingual work in the model picker. These model IDs and
Qwen's image capability were verified against OpenRouter's live catalogue.
Other providers remain available for explicit choices and fallback.

## Implemented and verified

| Requirement | Evidence |
|---|---|
| Short analytical questions retain the strategy model | Routing regression tests, non-streaming endpoint tests, and a real OpenRouter DeepSeek conversation using “Which names have pronunciation risks?” |
| Analytical answers finish without a full deliverable review | Prompt pipeline regression tests cover a long analytical answer; the real DeepSeek test completes successfully. Full deliverables retain automatic review, with a cancellable 30-second deadline. |
| Pinned models are respected | Routing tests and endpoint tests; selected image-capable OpenRouter models are retained using cached catalogue capabilities. |
| Mobile owner and due-date editing | Browser tests at 375px and 768px select a step, save both fields, open its workspace explicitly, and verify the saved plan when returning. Desktop planning is also covered. |
| Project isolation | Negative endpoint tests reject foreign thread IDs before running agents and prevent cross-project message deletion. Resume checks both project and user before revealing or continuing a checkpoint. |
| Production checkpoint API | Resume tested against an actual `AsyncSqliteSaver` SQLite checkpoint, in addition to negative scope tests. |
| Qwen image understanding | Real Auto multimodal request identifies a red test image in English and Chinese; metadata and usage records identify OpenRouter/Qwen. |
| Bilingual delivery | Real Qwen generation produces paired English/Traditional Chinese naming rows, persists them, saves an output and exports all six formats. |
| Fragmented bilingual streams | Provider HTTP tests split Chinese, emoji and accented text into individual bytes. Incremental UTF-8 decoding preserves the entire response. |
| Office exports | Bilingual Word and PowerPoint opened and rendered through LibreOffice. Chinese headings, candidate names and rationale were visually inspected. Word uses landscape pages for wide tables; Office files explicitly declare an East Asian font. |
| InDesign package and script | IDML tests cover well-formed XML, unique IDs, resolvable references, pagination and CJK text retention. Generated UXP JavaScript executes against a DOM harness with bilingual/escaped text and brand styling. |

## Repeatable checks

Run from `apps/api`:

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest tests/integration/test_bilingual_delivery.py -m integration -v -s
```

The paid file tests bilingual delivery across exports, Auto Qwen image
understanding, and the exact short analytical DeepSeek follow-up. Individual
successful live runs verified all three. Provider latency varies; the tested
DeepSeek follow-up took about 159 seconds despite skipping automatic review.

Run from `apps/web`:

```sh
pnpm exec playwright test e2e/studio-planning.spec.ts e2e/studio-experience.spec.ts e2e/studio-permissions.spec.ts e2e/decisions-exports.spec.ts e2e/chat-polish.spec.ts
pnpm exec tsc --noEmit
pnpm build
```

All 43 selected browser tests passed, including a real organization viewer
whose role was promoted to member. TypeScript and the production web build
passed. The workflow knowledge generator reports no drift.

The full backend run passed 452 tests before the two fragmented-UTF-8 cases
were added. The final focused run passed all 55 stream, export and prompt
pipeline tests, including those two cases against the corrected decoder.

## Production-container follow-up

Further checks reproduced and fixed three deployment defects:

- `complete()` and ordinary `stream()` could fall back from image inputs to
  text-only DeepSeek. All router entry points now share image-aware fallback
  selection: OpenRouter/Qwen first, with text-only fallbacks skipped. Three
  transport regressions verify the selected model, intact image payload and
  usage attribution. The full backend run after this fix passed 457 tests.
- The old API image omitted shared resources and resolved the deck schema
  under `/packages`, so the built image lost the naming playbook and failed
  schema validation. The root-context build now preserves the repository
  hierarchy and bundles all prompts, playbooks, schemas and Hermes skills.
  It installs locked dependencies, runs as UID 10001 and uses persistent data
  paths. Real container HTTP checks passed for registration, Secure/HttpOnly
  cookies, every export endpoint, streamed responses and checkpoint/output
  recovery after an API process restart.
- Knowledge generation depended on an unversioned sibling repository, and
  the drift workflow used paths outside this Git repository. Canonical
  commands now live under `packages/workflow-commands`; clean-checkout tests
  reproduce the generated knowledge, reject a missing skill bundle and stop
  generation before modifying outputs when a command is absent. All 30
  knowledge/prompt-pipeline checks passed.

Both API and web images built successfully. The isolated two-container check
passed cookie forwarding, delivered 142 SSE chunks incrementally through
Next.js, and verified authenticated 429 responses with `Retry-After`.
The temporary containers and network were removed after the check.

The new enterprise workflow runs backend tests and these container checks;
both workflow files pass `actionlint`. The workflow has not been pushed or
run on GitHub during this local verification.

Container changes require the database to be in the mounted `/app/data`
directory and existing data to be writable by UID 10001. An old container may
have its database at the non-persistent `/app/brandstack.db` path; back it up
and migrate it before replacement. No deployed containers were changed here.

Verification artifacts from the real Qwen run, with corrected Office exports
and rendered PDFs, are retained locally in
`/tmp/brandstack-enterprise-verification/`. Headless LibreOffice needed an
explicit fontconfig file including system CJK fonts; text extraction alone
had not detected the missing rendered glyphs. The document itself does not
embed fonts, so receiving systems need an appropriate CJK font installed.

## Provider interruption and review follow-up

Provider errors now produce safe HTTP 502/503 responses or terminal SSE error
events. Failed generations are not stored as assistant answers, do not create
successful usage records, and do not continue into brief extraction or review.
The router retries or changes providers only before any text has been shown;
partial streams cannot be duplicated by internal retries or mixed with a
fallback answer. Fallback metadata, saved messages and usage identify the
provider/model that actually answered.

Public model calls have a configurable total deadline of 240 seconds across
retries and fallbacks (`LLM_REQUEST_TIMEOUT_SEC`). Cancellation tests verify
that timed-out work stops before it can return or record a late answer.
OpenAI-compatible streams require `[DONE]`; Anthropic streams require
`message_stop`. A clean socket close alone is not proof of completion.

Automatic review uses a compact eight-score prompt, a 1,600-token limit and
OpenRouter's low reasoning effort, retaining the 30-second review deadline.
Incomplete reviews are visibly marked and contain no invented scores. Failed
automatic revisions keep the original draft and do not claim improvement.
Terminal chat/resume errors preserve the request, offer Retry, and retain a
newly typed composer draft.

The full backend suite passed **481 tests** (14 integration tests deselected).
All **48 selected browser tests** passed: the initial run passed 47, and the
real organization-permissions test passed on rerun after the local API was
started. TypeScript passed. Both updated production images built; API checks
passed all six exports and restart recovery. The production web/API proxy
again delivered 142 SSE chunks incrementally and passed cookie and rate-limit
checks. Workflow knowledge reports no drift and both CI files pass actionlint.
These container checks use mock generation; they do not prove live-provider
availability.

The paid OpenRouter full-positioning check also passed after these changes:
the initial response qualified as a full deliverable, the stream reached
automatic review and completion without a terminal error, and generation
and review both left real-provider usage records. This run took 272 seconds.
Earlier live checks passed brainstorm, manual output critique and fallback
after a rejected key. The compact review controls are covered by regression
tests; this single paid success does not establish a latency service level.

The final live gate was strengthened to require review status `complete` and
all eight valid score dimensions, rather than accepting the presence of a
critique event and a usage record alone. It passed in **155 seconds**, including
an automatic revision after a weak cultural-grounding score. The retained
synthetic-project stream is at
`/tmp/brandstack-paid-score-proof-20261113/test_content_step_chat_runs_se0/positioning-stream.sse`.

The deployment verifier had five false-success cases: terminal errors followed
by completion, missing chunk text, empty completion payloads, changed final
answers and unresolved Auto metadata. All five were reproduced as failures
of the verifier, then corrected. Its six regression cases and the prompt
pipeline checks passed together (**34 tests**). The verifier now validates SSE
payloads, requires an actual provider, rejects terminal errors and checks that
the completed answer matches the streamed text.

## Customer-side InDesign acceptance and scope clarification

- Open IDML and run `.idjs` in licensed InDesign on a customer/test machine.
  InDesign need not be installed on this development machine. The harness cannot establish native font substitution,
  overset behavior or UXP compatibility. Verify the UXP plugin there too.
- Deployment is outside the current scope, per the user's clarification.
  The deployed HTTPS/proxy check in `docs/release-checklist.md`, including
  unbuffered SSE, cookie flags, rate limits and actual provider usage.
  A read-only health request to the configured `design.skumyol.com` URL did
  not complete a TLS connection in this follow-up. A separate socket check
  resolved `147.93.110.53` and connected to TCP port 443, but the TLS handshake
  timed out. The local HTTP proxy test
  is separate evidence and does not establish that deployment's health.
- Review bilingual naming and pronunciation judgements for each client
  deliverable; automated language-presence checks do not establish cultural
  or linguistic accuracy.

The HTTPS failure is a recorded observation, not a blocker for the current
work. Native InDesign compatibility remains unverified until a customer/tester
opens the exports in their licensed installation. IDML handoff remains available
without a plugin. The user subsequently requested the InDesign panel itself;
its implementation and verification follow below.

## Implemented InDesign customer panel

The panel now has working sign-in and action bindings, explicit output
selection, project refresh/filtering, source version/status labels and a
visible status footer. Imports append to the active document without replacing
customer pages; long text threads into continuation pages. Stored source
labels associate stories with the exact Studio API URL, project, output and
version. Updates skip locally edited text, native tables and newer imports.
Brand styling applies to linked stories; layout checks report overset, empty
frames, font availability and local edits.

Copy-back previews only linked project stories, reads threaded stories once,
includes locally edited titles, and creates a separate draft through
`POST /projects/{id}/indesign/copy-back`. Project editor permissions and source
output ownership are enforced in the API. A database unique constraint and
payload hash make retries return the original draft and reject changed payloads
using the same request ID. Original outputs, approvals and workflow status stay
intact.

The panel uses bearer authentication with cookies omitted; passwords are never
persisted. Optional remembered tokens use UXP secure storage. Remote URLs must
use HTTPS, requests have a deadline and redirects are disabled. The packaging
command generates matching client/manifest origin lists rather than allowing
arbitrary domains. The invalid prototype filesystem permission declaration was
also corrected to Adobe's `plugin` permission value.

Verification passed: **498 backend tests**, **21 Node panel tests**, **3 rendered
browser checks** at 300px/350px, TypeScript and actionlint. The focused backend
coverage includes an actual Node panel-client HTTP round trip through login,
project/output/deck reads and idempotent bilingual copy-back against the API.
No paid model calls or deployment changes were needed for the panel work.
The CI workflow now includes panel behavior and browser checks.

`dist/brandstack-indesign-panel-1.1.0.zip` is the prepared development source
bundle for Adobe UDT. `scripts/package_indesign_plugin.py` prepares a bundle for
a customer's reachable Studio URL and Adobe-issued plugin ID. The source ZIP
is not a CCX installer or proof of native compatibility. Native loading, CORS,
font shaping, layout and Undo must be piloted on a customer's licensed InDesign
18.5+ installation before packaging/distributing the final CCX. The plugin
README contains the complete acceptance checklist and current rich-text limits.
