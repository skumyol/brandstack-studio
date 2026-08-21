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
            return await _web_search(args.get("query", ""), args.get("max_results", 5))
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


async def _web_search(query: str, max_results: int = 5) -> str:
    """Search the web using DuckDuckGo's HTML endpoint (no API key needed)."""
    if not query.strip():
        return "Error: empty search query"

    max_results = min(max_results, 10)
    results = []

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                "https://html.duckduckgo.com/html/",
                params={"q": query},
                headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"},
            )
            if resp.status_code != 200:
                return f"Web search failed (status {resp.status_code})"

            text = resp.text
            # Parse result snippets from DuckDuckGo HTML
            snippets = re.findall(r'class="result__snippet">(.*?)</a>', text, re.DOTALL)
            titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', text, re.DOTALL)
            hrefs = re.findall(r'class="result__url"[^>]*href="(.*?)"', text)

            for i in range(min(len(snippets), max_results)):
                title = re.sub(r"<[^>]+>", "", titles[i]) if i < len(titles) else ""
                snippet = re.sub(r"<[^>]+>", "", snippets[i]).strip()
                results.append(f"**{title}**\n{snippet}")

    except httpx.TimeoutException:
        return "Web search timed out. Try a more specific query."
    except Exception as e:
        return f"Web search error: {e}"

    if not results:
        return f"No results found for '{query}'."

    return f"Web search results for '{query}':\n\n" + "\n\n---\n\n".join(results)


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

    try:
        result = await model_router.complete(provider, model, messages, temperature=0.3)
        return f"Vision analysis:\n\n{result}"
    except Exception as e:
        return f"Vision analysis failed: {e}"
