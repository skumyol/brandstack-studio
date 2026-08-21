# Hermes Streaming Decision

## Context

Hermes `hermes -z "<prompt>"` returns only the final text — no token streaming.
The BrandStack chat UX uses SSE streaming for real-time token display.
This creates a gap: Hermes responses would appear as a single chunk after the full agent loop completes.

## Options Considered

### Option A: ACP/PTY Streaming (Phase 2)
- Use Hermes ACP (stdio/JSON-RPC) protocol to stream tokens in real-time
- Pros: True interactive streaming, same UX as specialist agents
- Cons: Heavier integration, ACP protocol is not well-documented, requires PTY management
- Risk: ACP may not expose intermediate tokens reliably; debugging complexity
- **Status: Not implemented.** The actual Phase 2 implementation uses simple line-by-line stdout reading (Option C variant), not the ACP protocol.

### Option B: Async-Only (Phase 1, streaming deferred)
- Accept Hermes as async-only for MVP — `hermes -z` runs to completion, then chunk the final text
- Pros: Simple, reliable, ships fast, no protocol risk
- Cons: User waits with no feedback until Hermes finishes (could be 10-30s for tool-heavy tasks)
- Mitigation: Show "Hermes is thinking..." indicator with elapsed time; chunk final text into ~50 token segments for smooth display

### Option C: Hybrid — `hermes chat -q` with PTY scraping
- Use `hermes chat -q` (includes tool output in transcript) with PTY to capture stdout line-by-line
- Pros: Some intermediate output visible (tool calls, reasoning)
- Cons: PTY management is fragile, output format not stable, tool traces may confuse users

## Decision

**Option B for Phase 1 (17A/17B), Option A pulled forward to Phase 2 (17D).**

Rationale:
1. Phase 1 goal is proving the Hermes runtime works end-to-end with BrandStack RAG
2. ACP protocol stability is unverified — betting on it for MVP is risky
3. The "thinking..." indicator + chunked output provides acceptable UX
4. Phase 2 can upgrade to ACP streaming once the bridge is proven

## Implementation

### Phase 1 (17A/17B): Async-only with chunked output
- `HermesBridge.run()` calls `hermes -z` via `asyncio.create_subprocess_exec`
- On completion, chunk the final text into ~200-char segments
- Emit each chunk via `get_stream_writer()` with a small delay (10ms) for smooth display
- Frontend shows "Hermes is thinking..." with elapsed timer while waiting
- Timeout: `HERMES_TIMEOUT_SEC` (default 120s) — if exceeded, emit error event

### Phase 2 (17D): Line-by-line stdout streaming — IMPLEMENTED
- `HermesBridge._run_line_stream()` reads stdout line-by-line via `asyncio.subprocess.PIPE`
- Each line is yielded immediately as a chunk — real-time streaming
- This is **not** ACP protocol — it simply reads `hermes -z` stdout line-by-line
- Timeout and error handling identical to chunked mode
- `run()` method dispatches to `_run_line_stream()` or `_run_chunked()` based on `HERMES_STREAMING_MODE`
- Falls back gracefully: if line-stream mode encounters errors, standard `HermesError` is raised and `hermes_node` falls back to `chat_node`
- Skill mutation logging runs after both modes complete

### Config
- `HERMES_STREAMING_MODE`: `chunked` (default, Phase 1) | `line` (Phase 2) | `acp` (alias for `line`, backward-compatible)
- `HERMES_CHUNK_SIZE`: 200 (chars per chunk in chunked mode)
- `HERMES_CHUNK_DELAY_MS`: 10 (delay between chunks for smooth display)
