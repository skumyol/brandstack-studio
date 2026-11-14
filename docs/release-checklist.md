# Release checklist

Deployment is outside the current scope. CI runs backend tests, workflow
knowledge checks, both production container builds and isolated runtime/proxy
checks. The deployment section below is a future operations checklist, not a
gate for this work. InDesign runs on the customer's machine; installing it on
the development machine is not required. Native acceptance can be performed
with a customer or tester who has a licensed installation.

For a local container verification pass, build the images as shown in the
README, then run `python3 scripts/check_container_stack.py`. This verifies
the real Next.js proxy, Secure/HttpOnly cookie forwarding, incremental SSE and
authenticated rate limits with disposable containers and mock responses.
`scripts/check_api_container.py` additionally verifies bundled agent resources,
all seven exports and disk checkpoint recovery after an API process restart.
These HTTP checks do not prove deployed HTTPS or paid-provider billing.

## Decisions already made

- **Auto model routing** — `MODEL_ROUTING_POLICY=openrouter_first` is the default. Auto uses OpenRouter whenever that key exists, so there is one bill and one rate-limit pool. Set `MODEL_ROUTING_POLICY=category` to send strategy to OpenAI, critique to Anthropic, extraction to DeepSeek, and creative to NVIDIA when those keys exist. The policy only affects Auto; an explicit model choice always wins. See `apps/api/app/services/model_routing.py`.
- **Short analysis** — questions such as “Which names have pronunciation risks?” keep the step's normal model tier. Only recognised simple follow-ups in an existing conversation use the fast tier. This applies to streaming and non-streaming chat; pinned models still win.
- **OpenRouter models** — DeepSeek V4 Pro 0813 handles strategy by default; Qwen 3.8 Flash handles image inputs and bilingual work when selected. Both IDs and Qwen's image-input capability were checked against the live OpenRouter catalogue. OpenRouter is first in the provider fallback order too. Other providers remain available for explicit choices or when an OpenRouter key is unavailable.
- **Automatic review** — analytical questions skip the full-deliverable review loop. Automatic reviews of deliverables use a compact eight-score response with low OpenRouter reasoning effort and a 30-second deadline (`AUTO_CRITIQUE_TIMEOUT_SEC`). A timeout or incomplete score set preserves the draft and visibly marks the review incomplete. Failed automatic revisions retain the original draft.
- **Provider failures** — model calls have a total 240-second deadline across retries and fallbacks (`LLM_REQUEST_TIMEOUT_SEC`, positive seconds). Interrupted streams produce a terminal error without saving an assistant answer or claiming completion. Once text is visible, the router does not retry or mix in another provider's answer. The interface preserves the request and offers Retry.
- **Mobile planning** — selecting a workflow step keeps Workflow open so its owner and due date can be edited. “Open step workspace” opens the selected step. Browser checks cover 375px, 768px and desktop widths.
- **Export scope** — PDF, Markdown, Word, PowerPoint, IDML, `.idjs`, and Deck JSON exports are studio tools. They require a signed-in studio member and include private drafts. Client review links show shared work only and cannot reach any export (`tests/test_export_experience.py`). If clients ever get an export button, filter it to `reviewed`/`approved`/`used_in_deck` the way `routers/client_access.py` does.
- **Usage billing** — every LLM call records usage under the provider that actually answered, including after a fallback (`tests/test_usage_billing.py`).

## 1. Real paid provider (once per provider you sell on)

Put at least one key in the repo-root `.env`. Preferably also add a key for a fallback-chain provider (`NVIDIA_API_KEY`, `OPENROUTER_API_KEY`, or `DEEPSEEK_API_KEY`). Then run:

```bash
cd apps/api && uv run pytest tests/integration -m integration -v
```

`test_paid_provider_e2e.py` runs the following against the real provider and checks the usage trail for each:

- brainstorm
- a content-step chat with self-critique
- an output critique
- a rejected-key fallback

The cost is a few cents. Afterwards, compare `GET /usage/records` with the provider's own billing dashboard for the same window.

## 2. Future deployment-environment pass (outside current scope)

Use a dedicated studio account that has a provider key saved in Settings:

```bash
BRANDSTACK_EMAIL=... BRANDSTACK_PASSWORD=... \
  python scripts/verify_deployment.py https://<your-domain> --rate-limit
```

The script exercises the real proxy path that browsers use:

- health
- an HttpOnly cookie that is also Secure on https (this needs `APP_ENV=production`)
- real provider keys
- a paid brainstorm that streams incrementally through the proxy (it fails if the proxy buffers SSE)
- valid SSE payloads, an actual provider, no terminal errors, and a completed answer identical to the streamed text
- a billed usage record
- a 429 with `Retry-After`

`--rate-limit` locks the check account out for one window. Leave it off for routine runs.

**Known deploy risk:** the rate limiter keys anonymous requests (login, register) by `request.client.host`. Behind the Next.js proxy, that is the web container's address, so all anonymous visitors share one `RATE_LIMIT_REQUESTS`-per-minute bucket. One noisy client can block logins for everyone. Signed-in users are keyed per user and are unaffected. Before launch, either run uvicorn with `--proxy-headers --forwarded-allow-ips=<web container>` and stop publishing the API port publicly, or raise the limit for auth routes.

## 3. Customer-side InDesign acceptance (needs a licensed customer/test machine)

Start with IDML file handoff: export in BrandStack, then have the customer use
File → Open in their own InDesign. This path needs no BrandStack plugin or
running API connection. A live UXP panel is a separate integration pilot and
requires an API URL reachable from that customer's machine. `localhost` in
their plugin refers to their own computer, not the developer's computer.

1. In the app, export **IDML** and **InDesign (.idjs)** from a project with long, multi-section outputs (including CJK text).
2. Open the `.idml` in InDesign and check the following:
   - every story is present
   - nothing is overset
   - headings stay with their text
   - the brand fonts and colours from the style profile are applied
3. Run the `.idjs` via **Window → Utilities → Scripts** and check the same things.
4. Load `packages/indesign-plugin` with the UXP Developer Tool (see its README). Connect it to the deployed URL, pull an output into a document, and use **Export Copy Back**.

Package structure and script syntax are covered by tests. Opening the files in InDesign is the only remaining proof.

## 4. Bilingual delivery

```bash
cd apps/api && uv run pytest tests/integration/test_bilingual_delivery.py -m integration -v -s
```

This paid check generates English/Traditional Chinese naming rows through the
real streaming graph, checks persistence and usage, saves the output, and
exports PDF, Markdown, Deck JSON, Word, PowerPoint, IDML and UXP JavaScript. It prints
the retained artifact directory for review. Review both languages, pronunciation
judgements and native typography before client delivery. Automated language
presence checks alone do not establish translation quality.

Word and PowerPoint explicitly set an East Asian font (`Arial Unicode MS`);
the receiving/rendering machine needs this font or a suitable CJK substitute.
Wide Word tables use a landscape page. Headless LibreOffice verification needs
a fontconfig configuration that includes the installed system CJK fonts; text
extraction alone can pass even when the renderer paints blank glyphs.

Provider catalogues can advertise models unavailable to a particular account.
Recheck actual completions when changing defaults, not just the catalogue.
OpenRouter is the default provider. The optional NVIDIA fallback was also
updated to Mistral Large 4 after Medium 3.5 returned 410; it does not take
precedence over OpenRouter.
