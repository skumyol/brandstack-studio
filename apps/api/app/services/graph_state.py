"""
LangGraph state definition for BrandStack workflow.

This state flows through the graph nodes, carrying project context,
chat messages, and workflow metadata. It persists across invocations
via checkpointing (Phase 3).
"""
from __future__ import annotations

from typing import Any, Annotated
from typing_extensions import TypedDict

from langgraph.graph.message import add_messages


class GraphState(TypedDict):
    """State that flows through the BrandStack workflow graph.

    Fields:
        project_id: Database project ID
        user_id: Database user ID
        workflow_step: Current step key (intake, context_analysis, etc.)
        agent: Agent persona key (brand_strategist, hospitality_specialist, etc.)
        provider: LLM provider (nvidia, openrouter, deepseek, mock, etc.)
        model: Specific model name for the provider
        thread_id: Chat thread ID for message persistence
        user_message: The user's input message for this turn
        messages: LangGraph message list (accumulated via add_messages reducer)
        context: Retrieved project context dict (brief, outputs, brainstorm, etc.)
        context_text: Flattened context text for prompt injection
        brief: Project brief markdown text
        response: The assistant's complete response text
        brief_updated: Whether brief auto-extraction changed any fields
        attachments: Optional multimodal attachments (images/PDFs as base64)
    """
    project_id: int
    user_id: int
    workflow_step: str
    agent: str
    provider: str
    model: str
    thread_id: int
    user_message: str
    messages: Annotated[list[Any], add_messages]
    context: dict[str, Any]
    context_text: str
    brief: str
    response: str
    brief_updated: bool
    attachments: list[dict] | None
    critique_scores: dict | None
    critique_content: str
    regenerated: bool
    tool_calls: list[dict] | None
    tool_results: list[dict] | None
    tool_iterations: int
