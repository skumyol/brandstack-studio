# Release checklist

Deployment is manual; there is no CI deploy. Everything that can run locally is already covered by `uv run pytest` (backend) and `pnpm test:e2e` (browser). The steps below are what local tests cannot prove. Run them once before the first paid release, and run step 2 after every deploy.

## Decisions already made

- **Auto model routing** — `MODEL_ROUTING_POLICY=openrouter_first` is the default. Auto uses OpenRouter whenever that key exists, so there is one bill and one rate-limit pool. Set `MODEL_ROUTING_POLICY=category` to send strategy to OpenAI, critique to Anthropic, extraction to DeepSeek, and creative to NVIDIA when those keys exist. The policy only affects Auto; an explicit model choice always wins. See `apps/api/app/services/model_routing.py`.
- **Export scope** — Markdown, Word, PowerPoint, IDML, `.idjs`, and Deck JSON exports are studio tools. They require a signed-in studio member and include private drafts. Client review links show shared work only and cannot reach any export (`tests/test_export_experience.py`). If clients ever get an export button, filter it to `reviewed`/`approved`/`used_in_deck` the way `routers/client_access.py` does.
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

## 2. Deployment-environment pass (after every deploy)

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
- a billed usage record
- a 429 with `Retry-After`

`--rate-limit` locks the check account out for one window. Leave it off for routine runs.

**Known deploy risk:** the rate limiter keys anonymous requests (login, register) by `request.client.host`. Behind the Next.js proxy, that is the web container's address, so all anonymous visitors share one `RATE_LIMIT_REQUESTS`-per-minute bucket. One noisy client can block logins for everyone. Signed-in users are keyed per user and are unaffected. Before launch, either run uvicorn with `--proxy-headers --forwarded-allow-ips=<web container>` and stop publishing the API port publicly, or raise the limit for auth routes.

## 3. Native InDesign (needs licensed InDesign)

1. In the app, export **IDML** and **InDesign (.idjs)** from a project with long, multi-section outputs (including CJK text).
2. Open the `.idml` in InDesign and check the following:
   - every story is present
   - nothing is overset
   - headings stay with their text
   - the brand fonts and colours from the style profile are applied
3. Run the `.idjs` via **Window → Utilities → Scripts** and check the same things.
4. Load `packages/indesign-plugin` with the UXP Developer Tool (see its README). Connect it to the deployed URL, pull an output into a document, and use **Export Copy Back**.

Package structure and script syntax are covered by tests. Opening the files in InDesign is the only remaining proof.
