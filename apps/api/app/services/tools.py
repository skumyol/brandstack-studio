"""
Tool definitions and executors for LangGraph tool calling (Phase 12A).

Tools available to the AI during chat:
- web_search: Search the web for real-time information
- vision_analyze: Analyze an image in detail using the model's vision capability
- file_read: Read a project's source material or output document by ID
- cross_project_search: Search across all user's projects for relevant outputs

Tool schemas follow the OpenAI function-calling format so they work with
OpenAI-compatible providers (OpenAI, OpenRouter, DeepSeek, Qwen).
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.models import OutputDocument, SourceMaterial, User

log = logging.getLogger("brandstack")

MAX_TOOL_ITERATIONS = 3

# ─── Tool Definitions (OpenAI function-calling format) ───────────────────

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for current information. Use for competitor research, market trends, cultural references, or any real-time data needed for brand strategy work.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query (be specific and concise)",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum number of results to return (default 5, max 10)",
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cross_project_search",
            "description": "Search across all your projects for relevant outputs and saved content. Use when the user asks about past work, similar projects, or prior research.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query — keywords to match against output titles and content",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "file_read",
            "description": "Read a specific output document or source material from the current project by its ID. Use when the user references a specific document or when you need to recall saved content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "document_id": {
                        "type": "integer",
                        "description": "The ID of the output document to read",
                    },
                    "document_type": {
                        "type": "string",
                        "enum": ["output", "source"],
                        "description": "Whether to read an output document or source material (default: output)",
                        "default": "output",
                    },
                },
                "required": ["document_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "vision_analyze",
            "description": "Analyze an image in detail. Use when the user asks about visual references, brand imagery, or design inspiration. Provide either an image URL or a base64 data URI.",
            "parameters": {
                "type": "object",
                "properties": {
                    "image_url": {
                        "type": "string",
                        "description": "URL or base64 data URI of the image to analyze",
                    },
                    "question": {
                        "type": "string",
                        "description": "Specific question about the image (default: general analysis)",
                        "default": "Describe this image in detail, focusing on brand-relevant visual elements.",
                    },
                },
                "required": ["image_url"],
            },
        },
    },
]

TOOL_NAMES = {t["function"]["name"] for t in TOOL_DEFINITIONS}


# ─── Tool Executors ──────────────────────────────────────────────────────


async def execute_tool(
    name: str,
    args: dict[str, Any],
    *,
    db: Session,
    user: User,
    project_id: int,
    model_router=None,
    provider: str = "",
    model: str = "",
) -> str:
    """Execute a tool by name with the given arguments.

    Returns the tool result as a string (to be appended to the conversation).
    """
    if name not in TOOL_NAMES:
        return f"Error: Unknown tool '{name}'"

    try:
        if name == "web_search":
            return await _web_search(args.get("query", ""), args.get("max_results", 5), model_router=model_router)
        elif name == "cross_project_search":
            return await _cross_project_search(db, user, args.get("query", ""))
        elif name == "file_read":
            return _file_read(db, project_id, args.get("document_id"), args.get("document_type", "output"))
        elif name == "vision_analyze":
            return await _vision_analyze(args.get("image_url", ""), args.get("question", ""), model_router, user, provider, model)
    except Exception as e:
        log.error(f"Tool '{name}' failed: {e}")
        return f"Tool error: {e}"

    return "Tool returned no result."


def _format_results(query: str, results: list[dict], source: str) -> str:
    if not results:
        return f"No results found for '{query}'."
    lines = [f"Web search results for '{query}' (via {source}):"]
    for r in results:
        title = (r.get("title") or "").strip() or r.get("url", "")
        lines.append(f"**{title}**\n{(r.get('snippet') or '').strip()}\nSource: {r.get('url', '')}")
    return "\n\n---\n\n".join(lines)


async def _search_tavily(query: str, max_results: int, api_key: str) -> list[dict]:
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"query": query, "max_results": max_results, "search_depth": "basic"},
        )
        resp.raise_for_status()
        return [{"title": r.get("title"), "url": r.get("url"), "snippet": r.get("content")}
                for r in resp.json().get("results", [])][:max_results]


async def _search_brave(query: str, max_results: int, api_key: str) -> list[dict]:
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(
            "https://api.search.brave.com/res/v1/web/search",
            headers={"X-Subscription-Token": api_key, "Accept": "application/json"},
            params={"q": query, "count": max_results},
        )
        resp.raise_for_status()
        return [{"title": r.get("title"), "url": r.get("url"), "snippet": re.sub(r"<[^>]+>", "", r.get("description", ""))}
                for r in resp.json().get("web", {}).get("results", [])][:max_results]


async def _search_openrouter(query: str, max_results: int, api_key: str, model: str) -> list[dict]:
    """OpenRouter's web plugin: a fast model answers with live results and url_citation annotations."""
    from app.core.config import get_settings
    settings = get_settings()
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "HTTP-Referer": settings.openrouter_referer, "X-Title": "BrandStack Studio"},
            json={
                "model": model,
                "plugins": [{"id": "web", "max_results": max_results}],
                "messages": [{"role": "user", "content": (
                    f"Search the web for: {query}\n\nReturn up to {max_results} of the most relevant findings as a "
                    "bulleted list. Each bullet: a factual 1–2 sentence summary followed by the source URL. "
                    "No commentary, no recommendations."
                )}],
            },
        )
        resp.raise_for_status()
        message = (resp.json().get("choices") or [{}])[0].get("message", {})
    results = []
    for ann in message.get("annotations") or []:
        cite = ann.get("url_citation") or {}
        if cite.get("url"):
            results.append({"title": cite.get("title"), "url": cite.get("url"), "snippet": cite.get("content", "")[:400]})
    summary = (message.get("content") or "").strip()
    if summary:
        results.insert(0, {"title": "Summary of findings", "url": "", "snippet": summary[:3000]})
    return results[: max_results + 1]


async def _search_duckduckgo(query: str, max_results: int) -> list[dict]:
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"DuckDuckGo returned status {resp.status_code}")
        text = resp.text
    snippets = re.findall(r'class="result__snippet">(.*?)</a>', text, re.DOTALL)
    titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', text, re.DOTALL)
    hrefs = re.findall(r'class="result__url"[^>]*href="(.*?)"', text)
    return [{
        "title": re.sub(r"<[^>]+>", "", titles[i]) if i < len(titles) else "",
        "url": hrefs[i] if i < len(hrefs) else "",
        "snippet": re.sub(r"<[^>]+>", "", snippets[i]),
    } for i in range(min(len(snippets), max_results))]


async def _web_search(query: str, max_results: int = 5, model_router=None) -> str:
    """Search the web through the first configured provider that works.

    Order: Tavily (TAVILY_API_KEY) → Brave (BRAVE_SEARCH_API_KEY) → OpenRouter
    web plugin (the user's OpenRouter key) → DuckDuckGo HTML (often blocks
    automated requests). Results always carry source URLs for citation.
    """
    if not query.strip():
        return "Error: empty search query"
    from app.core.config import get_settings
    settings = get_settings()
    max_results = max(1, min(int(max_results or 5), 10))

    attempts: list[tuple[str, Any]] = []
    if settings.tavily_api_key:
        attempts.append(("Tavily", lambda: _search_tavily(query, max_results, settings.tavily_api_key)))
    if settings.brave_search_api_key:
        attempts.append(("Brave Search", lambda: _search_brave(query, max_results, settings.brave_search_api_key)))
    if model_router is not None:
        try:
            or_key = model_router._get_all_keys().get("openrouter")
        except Exception:
            or_key = None
        if or_key:
            attempts.append(("OpenRouter web search", lambda: _search_openrouter(query, max_results, or_key, settings.openrouter_search_model)))
    attempts.append(("DuckDuckGo", lambda: _search_duckduckgo(query, max_results)))

    failures = []
    for source, run in attempts:
        try:
            results = await run()
            if results:
                formatted = _format_results(query, results, source)
                if source == "OpenRouter web search":
                    try:  # bill the search call like any other model call
                        model_router.record_llm_usage("openrouter", settings.openrouter_search_model,
                                                      [{"role": "user", "content": query}], formatted,
                                                      agent="web_search", workflow_step="research")
                    except Exception as e:
                        log.warning(f"web_search usage recording failed: {e}")
                return formatted
            failures.append(f"{source}: no results")
        except Exception as e:
            log.warning(f"web_search via {source} failed: {e}")
            failures.append(f"{source}: {str(e)[:120]}")
    return (
        f"Web search is unavailable right now ({'; '.join(failures)}). "
        "Do not invent findings; tell the strategist which facts need checking. "
        "An admin can enable reliable search by setting TAVILY_API_KEY or BRAVE_SEARCH_API_KEY."
    )


async def _cross_project_search(db: Session, user: User, query: str) -> str:
    """Search across all user's projects using the existing cross-project search."""
    from app.services.context_retrieval import search_cross_project

    results = await search_cross_project(db, user, query)
    if not results:
        return f"No cross-project results found for '{query}'."

    lines = [f"Cross-project search results for '{query}':\n"]
    for r in results[:10]:
        lines.append(f"- **{r.get('project_name', '?')}** → {r.get('title', '?')} ({r.get('output_type', '?')}): {r.get('snippet', '')[:200]}")
    return "\n".join(lines)


def _file_read(db: Session, project_id: int, document_id: int | None, document_type: str = "output") -> str:
    """Read an output document or source material by ID."""
    if not document_id:
        return "Error: document_id is required"

    if document_type == "source":
        doc = db.query(SourceMaterial).filter(
            SourceMaterial.id == document_id,
            SourceMaterial.project_id == project_id,
        ).first()
        if not doc:
            return f"Source material #{document_id} not found in this project."
        return f"Source material: {doc.title}\n\n{doc.content[:5000]}"

    doc = db.query(OutputDocument).filter(
        OutputDocument.id == document_id,
        OutputDocument.project_id == project_id,
    ).first()
    if not doc:
        return f"Output document #{document_id} not found in this project."
    return f"Output: {doc.title} ({doc.output_type}, status: {doc.status})\n\n{doc.content_markdown[:5000]}"


def vision_model_for(provider: str, model: str, model_router=None) -> tuple[str, str]:
    """Pick a model that can actually read images.

    OpenRouter Auto uses Qwen for images when the text model cannot see them.
    Preserve a selected image-capable model, including those in the live model
    picker catalogue. Explicit choices on other providers remain unchanged.
    """
    from app.core.config import get_settings
    if provider != 'openrouter':
        return provider, model
    from app.services.openrouter_models import cached_image_support
    from app.services.models import SUPPORTED_MODELS
    capability = cached_image_support(model)
    known_vision_model = any(item.provider == provider and item.model == model and 'vision' in item.good_for for item in SUPPORTED_MODELS)
    if capability is True or (capability is None and known_vision_model):
        return provider, model
    return 'openrouter', get_settings().openrouter_vision_model


async def _vision_analyze(
    image_url: str,
    question: str,
    model_router,
    user: User,
    provider: str,
    model: str,
) -> str:
    """Analyze an image using the model's vision capability."""
    if not image_url:
        return "Error: image_url is required"

    if not model_router:
        return "Vision analysis not available — no model router configured."

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": question or "Describe this image in detail, focusing on brand-relevant visual elements."},
                {"type": "image_url", "image_url": {"url": image_url}},
            ],
        }
    ]

    provider, model = vision_model_for(provider, model, model_router)
    try:
        result = await model_router.complete(provider, model, messages, temperature=0.3)
        return f"Vision analysis:\n\n{result}"
    except Exception as e:
        return f"Vision analysis failed: {e}"


# ─── Tool gating for chat ────────────────────────────────────────

_RESEARCH_PATTERN = re.compile(
    r"\b(research|search|look\s*up|lookup|google|find\s+(out|info|information|examples|data)|"
    r"latest|recent|current|news|web|online|internet|source[sd]?|cite|citation|statistic|stats|"
    r"data\s+on|market\s+data|benchmark|competitor[s']*\s+(info|data|research|websites?)|"
    r"other\s+projects?|past\s+projects?|previous\s+projects?|similar\s+projects?|"
    r"attached|attachment|uploaded|this\s+(file|pdf|image|document))\b",
    re.IGNORECASE,
)


def wants_tools(user_message: str) -> bool:
    """Should this chat turn offer tools?

    A tool-enabled completion is non-streaming, so offering tools on every turn
    makes full deliverables arrive as one block after minutes. Only offer them
    when the strategist asks for research, past-project knowledge, or file analysis.
    """
    return bool(_RESEARCH_PATTERN.search(user_message or ""))


def with_tool_results(messages: list[dict], tool_results: list[dict], max_chars: int = 4000) -> list[dict]:
    """Fold tool results into the final user turn as plain text.

    Provider-agnostic: avoids sending role=tool messages to a streaming call
    that has no tool definitions.
    """
    blocks = []
    for item in tool_results:
        args = ", ".join(f"{k}={v}" for k, v in (item.get("args") or {}).items())
        blocks.append(f"### {item['tool']}({args})\n{str(item.get('result', ''))[:max_chars]}")
    note = (
        "\n\n---\nResearch gathered for this request (use what is relevant; say plainly if it was "
        "unavailable or inconclusive, and never present it as more certain than it is):\n\n"
        + "\n\n".join(blocks)
    )
    updated = [dict(m) for m in messages]
    for m in reversed(updated):
        if m.get("role") == "user":
            m["content"] = (m.get("content") or "") + note
            break
    return updated
