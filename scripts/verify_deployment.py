#!/usr/bin/env python3
"""
Post-deploy check for a manually deployed BrandStack Studio.

Run it against the public URL after each deploy. It goes through the same
Next.js /api proxy that browsers use and checks what local tests cannot:

  1. health      — API reachable through the web proxy
  2. auth        — login works; session cookie is HttpOnly (and Secure on https)
  3. providers   — the account has real provider keys (not preview/mock)
  4. sse         — a real streamed brainstorm arrives incrementally, not
                   buffered by the proxy, and finishes with a `done` event
  5. usage       — that stream left a billed usage record
  6. rate-limit  — (opt-in, --rate-limit) the limiter answers 429 + Retry-After

Steps 4–5 make one small paid model call. Step 6 sends RATE_LIMIT_REQUESTS+5
requests as the given user and locks that user out for one window, so
use a dedicated check account.

Usage:
  BRANDSTACK_EMAIL=ops@studio.com BRANDSTACK_PASSWORD=... \\
    python scripts/verify_deployment.py https://design.example.com [--project-id 12] [--rate-limit]

Stdlib only. Exit code 0 when every executed check passes.
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request

RESULTS: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str) -> bool:
    RESULTS.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<11} {detail}", flush=True)
    return ok


class Client:
    def __init__(self, base: str, api_prefix: str = "/api"):
        self.base = base.rstrip("/") + api_prefix
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def request(self, method: str, path: str, body: dict | None = None, timeout: float = 30):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", "Accept": "*/*"})
        try:
            return self.opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            return e

    def json(self, method: str, path: str, body: dict | None = None):
        resp = self.request(method, path, body)
        raw = resp.read().decode("utf-8", "replace")
        try:
            return resp.status, json.loads(raw) if raw else None, resp
        except json.JSONDecodeError:
            return resp.status, raw, resp


def check_health(c: Client) -> bool:
    status, body, _ = c.json("GET", "/health")
    return record("health", status == 200 and isinstance(body, dict) and body.get("ok") is True, f"HTTP {status}")


def check_auth(c: Client, email: str, password: str, https: bool) -> bool:
    status, body, resp = c.json("POST", "/auth/login", {"email": email, "password": password})
    if status != 200:
        return record("auth", False, f"login HTTP {status}: {str(body)[:120]}")
    cookies = resp.headers.get_all("Set-Cookie") or []
    flags = " ".join(cookies).lower()
    problems = []
    if not cookies:
        problems.append("no Set-Cookie")
    if "httponly" not in flags:
        problems.append("cookie not HttpOnly")
    if https and "secure" not in flags:
        problems.append("cookie not Secure on https")
    return record("auth", not problems, "; ".join(problems) or "HttpOnly session cookie set")


def check_providers(c: Client) -> bool:
    status, body, _ = c.json("GET", "/provider-keys")
    if status != 200 or not isinstance(body, list):
        return record("providers", False, f"HTTP {status}")
    names = sorted({k.get("provider") for k in body} - {"mock"})
    return record("providers", bool(names), ", ".join(names) or "no real provider keys — Auto will answer in preview mode")


def pick_project(c: Client, project_id: int | None) -> int | None:
    if project_id:
        return project_id
    status, projects, _ = c.json("GET", "/projects")
    if status == 200 and isinstance(projects, list):
        for p in projects:
            if p.get("name") == "Deployment check" and p.get("can_edit", True):
                return p["id"]
    status, created, _ = c.json("POST", "/projects", {"name": "Deployment check", "project_type": "hotel"})
    return created.get("id") if status == 200 and isinstance(created, dict) else None


def check_sse(c: Client, project_id: int) -> bool:
    body = {"message": "Give five one-line naming territories for a quiet riverside hotel.",
            "provider": "auto", "model": "auto", "agent": "brainstorm",
            "workflow_step": "brainstorm", "thread_id": 0}
    start = time.monotonic()
    resp = c.request("POST", f"/projects/{project_id}/chat/brainstorm/stream", body, timeout=330)
    if resp.status != 200:
        return record("sse", False, f"HTTP {resp.status}: {resp.read()[:200]!r}")
    ctype = resp.headers.get("Content-Type", "")
    chunk_times: list[float] = []
    chunks: list[str] = []
    full_response = None
    provider = ""
    done_at = None
    failed = ""
    event = ""
    for raw in resp:
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            try:
                data = json.loads(line[5:])
            except json.JSONDecodeError:
                failed = 'invalid event JSON'
                continue
            if not isinstance(data, dict):
                failed = 'invalid event payload'
                continue
            if event == 'error':
                failed = 'terminal error event'
            elif event == 'metadata':
                provider = data.get('provider', '')
            elif event == 'chunk':
                text = data.get('text')
                if not isinstance(text, str) or not text:
                    failed = 'invalid text chunk'
                elif done_at is not None:
                    failed = 'text received after completion'
                else:
                    chunks.append(text)
                    chunk_times.append(time.monotonic() - start)
            elif event == 'done':
                if done_at is not None:
                    failed = 'duplicate completion event'
                done_at = time.monotonic() - start
                full_response = data.get('full_response')
    problems = []
    if "text/event-stream" not in ctype:
        problems.append(f"Content-Type {ctype!r}")
    if failed:
        problems.append(f"provider error: {failed}")
    if provider not in {'openrouter', 'deepseek', 'qwen', 'openai', 'anthropic', 'nvidia'}:
        problems.append(f"served by {provider or 'unknown'} provider, not a paid one")
    if done_at is None:
        problems.append("no done event (connection cut or proxy timeout)")
    elif not isinstance(full_response, str) or not full_response.strip():
        problems.append('no completed answer in done event')
    elif full_response != ''.join(chunks):
        problems.append('completed answer differs from streamed text')
    if len(chunk_times) < 3:
        problems.append(f"only {len(chunk_times)} chunks")
    elif done_at and chunk_times[0] > 0.8 * done_at and done_at > 2:
        problems.append(f"first chunk at {chunk_times[0]:.1f}s of {done_at:.1f}s — proxy is buffering the stream")
    detail = (f"{provider}: {len(chunk_times)} chunks, first at {chunk_times[0]:.1f}s, done at {done_at:.1f}s"
              if chunk_times and done_at else "")
    return record("sse", not problems, "; ".join(problems) or detail)


def _usage_records(c: Client) -> list[dict] | None:
    status, body, _ = c.json("GET", "/usage/records?limit=20")
    return body if status == 200 and isinstance(body, list) else None


def latest_usage_id(c: Client) -> int:
    records = _usage_records(c) or []
    return max((r.get("id", 0) for r in records), default=0)


def check_usage(c: Client, before_id: int) -> bool:
    records = _usage_records(c)
    if records is None:
        return record("usage", False, "could not read /usage/records")
    new = [r for r in records if r.get("id", 0) > before_id and r.get("workflow_step") == "brainstorm"]
    paid = [r for r in new if r.get("provider") not in ("mock", None)]
    if not paid:
        return record("usage", False, "no new paid usage record for the stream" if not new else f"stream billed as {new[0].get('provider')}")
    r = paid[0]
    return record("usage", True, f"billed to {r.get('provider')}/{r.get('model')} ({r.get('input_tokens')} in / {r.get('output_tokens')} out tokens)")


def check_rate_limit(c: Client, limit: int) -> bool:
    last = None
    for _ in range(limit + 5):
        last = c.request("GET", "/projects")
        last.read()
        if last.status == 429:
            break
    if last is None or last.status != 429:
        return record("rate-limit", False, f"no 429 after {limit + 5} requests (limiter disabled or per-process?)")
    retry = last.headers.get("Retry-After")
    return record("rate-limit", bool(retry), f"429 with Retry-After={retry}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base_url", help="public web URL, e.g. https://design.example.com")
    ap.add_argument("--api-prefix", default="/api", help='path the web app proxies to the API (use "" to hit the API container directly)')
    ap.add_argument("--project-id", type=int, help="existing project to stream into (default: a 'Deployment check' project)")
    ap.add_argument("--rate-limit", action="store_true", help="also trip the rate limiter (locks the check user out for one window)")
    ap.add_argument("--rate-limit-requests", type=int, default=int(os.environ.get("RATE_LIMIT_REQUESTS", 100)))
    args = ap.parse_args()

    email, password = os.environ.get("BRANDSTACK_EMAIL"), os.environ.get("BRANDSTACK_PASSWORD")
    if not email or not password:
        print("Set BRANDSTACK_EMAIL and BRANDSTACK_PASSWORD for a studio account with a provider key.", file=sys.stderr)
        return 2

    c = Client(args.base_url, args.api_prefix)
    if check_health(c) and check_auth(c, email, password, args.base_url.startswith("https://")):
        check_providers(c)
        project_id = pick_project(c, args.project_id)
        if project_id is None:
            record("sse", False, "could not find or create a project to stream into")
        else:
            before = latest_usage_id(c)
            if check_sse(c, project_id):
                check_usage(c, before)
        if args.rate_limit:
            check_rate_limit(c, args.rate_limit_requests)

    failed = [name for name, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed" + (f" — failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
