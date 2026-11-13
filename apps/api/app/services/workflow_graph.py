"""
BrandStack workflow graph built with LangGraph.

This is the core of the hybrid LangGraph integration:
- FastAPI remains the HTTP/SSE layer
- LangGraph manages workflow state and node orchestration
- The existing ModelRouter is used directly inside nodes (no LangChain model wrapper)
- Streaming is done via get_stream_writer() inside nodes

Graph structure (Phase 1 + self-critique loop):

    START
      |
      v
    retrieve_context
      |
      v
    save_user_message
      |
      v
    chat  ──────────── END (non-content steps)
      |
      v (content-generating steps only)
    critique
      |
      v
    should_regenerate ── regenerate ── END
      |
      v (no weak scores)
    END

    (intake step also routes through intake_post before END)

Future phases will add per-step nodes, tool calling, and conditional branching.
"""
from __future__ import annotations
import logging
import aiosqlite
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.core.config import get_settings
from app.services.graph_state import GraphState
from app.services.graph_nodes import (
    retrieve_context_node,
    save_user_message_node,
    chat_node,
    intake_post_node,
    critique_node,
    regenerate_node,
    brainstorm_node,
    multimodal_node,
    hermes_node,
    should_run_critique,
    should_route_to_hermes,
)

log = logging.getLogger("brandstack")

# ── Checkpointer setup ───────────────────────────────────────────────────────
# AsyncSqliteSaver persists graph state per thread_id to a SQLite database file,
# enabling session state and streaming resume across server restarts.
# Uses checkpointer_db_path from settings (default: brandstack_checkpoints.db).
#
# init_checkpointer() is called on app startup (async) to set up AsyncSqliteSaver.
# get_checkpointer() returns the initialized checkpointer, or MemorySaver fallback
# if async init hasn't run yet (e.g., sync test contexts).

from langgraph.checkpoint.memory import MemorySaver as _MemorySaver

_checkpointer = None
_conn = None

def get_checkpointer():
    """Return the checkpointer. Falls back to MemorySaver if async init hasn't run."""
    global _checkpointer
    if _checkpointer is None:
        _checkpointer = _MemorySaver()
        log.info("MemorySaver checkpointer initialized (fallback — call init_checkpointer() for AsyncSqliteSaver)")
    return _checkpointer

async def init_checkpointer():
    """Initialize the AsyncSqliteSaver checkpointer for production persistence.

    Called from FastAPI startup event. Replaces any fallback MemorySaver.
    """
    global _checkpointer, _conn
    if _conn is not None:
        return _checkpointer  # Already initialized

    settings = get_settings()
    db_path = settings.checkpointer_db_path
    if not db_path:
        if _checkpointer is None:
            _checkpointer = _MemorySaver()
            log.info("MemorySaver checkpointer initialized (no checkpointer_db_path set)")
        return _checkpointer

    try:
        conn = await aiosqlite.connect(db_path)
        saver = AsyncSqliteSaver(conn)
        await saver.setup()
    except Exception as e:
        log.warning(f"Failed to init AsyncSqliteSaver, falling back to MemorySaver: {e}")
        _checkpointer = _MemorySaver()
        _conn = None
        return _checkpointer

    _conn = conn
    _checkpointer = saver
    log.info(f"AsyncSqliteSaver checkpointer initialized at {db_path}")
    return _checkpointer

async def close_checkpointer():
    """Close the checkpointer connection during app shutdown."""
    global _checkpointer, _conn
    if _conn is not None:
        await _conn.close()
        log.info("AsyncSqliteSaver checkpointer closed")
    _checkpointer = None
    _conn = None


def _route_after_chat(state: dict) -> str:
    """Single conditional edge from chat node.

    Routes to:
    - "intake_post" for intake step
    - "critique" for content-generating steps when the reply is a full
      deliverable (quick conversational answers skip self-critique)
    - "END" for everything else
    """
    if state.get('response') == '':
        return 'END'
    step = state.get("workflow_step", "")
    if step == "intake":
        return "intake_post"
    return should_run_critique(state)


def _route_after_critique(state: dict) -> str:
    """Conditional edge from critique node.

    Routes to "regenerate" if any score is weak and not already regenerated,
    otherwise "END".
    """
    if state.get("regenerated", False):
        return "END"

    scores = state.get("critique_scores", {})
    if not scores:
        return "END"

    has_weak = any(v == "weak" for v in scores.values())
    return "regenerate" if has_weak else "END"


def build_workflow_graph():
    """Build and compile the BrandStack workflow graph.

    Returns a compiled graph that can be invoked with:
        graph.ainvoke(initial_state, config)
    or streamed with:
        graph.astream(initial_state, stream_mode="custom")
    """
    workflow = StateGraph(GraphState)

    # Add nodes
    workflow.add_node("retrieve_context", retrieve_context_node)
    workflow.add_node("save_user_message", save_user_message_node)
    workflow.add_node("hermes", hermes_node)
    workflow.add_node("chat", chat_node)
    workflow.add_node("intake_post", intake_post_node)
    workflow.add_node("critique", critique_node)
    workflow.add_node("regenerate", regenerate_node)

    # Add edges
    workflow.add_edge(START, "retrieve_context")
    workflow.add_edge("retrieve_context", "save_user_message")

    # Conditional: route to hermes_node or chat_node based on agent
    workflow.add_conditional_edges(
        "save_user_message",
        should_route_to_hermes,
        {
            "hermes": "hermes",
            "chat": "chat",
        },
    )

    # Both hermes and chat route to the same post-chat conditional
    workflow.add_conditional_edges(
        "hermes",
        _route_after_chat,
        {
            "intake_post": "intake_post",
            "critique": "critique",
            "END": END,
        },
    )

    # Conditional: route after chat to intake_post, critique, or END
    workflow.add_conditional_edges(
        "chat",
        _route_after_chat,
        {
            "intake_post": "intake_post",
            "critique": "critique",
            "END": END,
        },
    )

    # intake_post → END
    workflow.add_edge("intake_post", END)

    # After critique: regenerate if weak scores, else END
    workflow.add_conditional_edges(
        "critique",
        _route_after_critique,
        {
            "regenerate": "regenerate",
            "END": END,
        },
    )
    workflow.add_edge("regenerate", END)

    return workflow.compile(checkpointer=get_checkpointer())


def build_brainstorm_graph():
    """Build and compile a simpler graph for brainstorm mode.

    Graph: START → retrieve_context → save_user_message → brainstorm → END

    No intake_post, no critique, no validation — brainstorm is freeform.
    """
    workflow = StateGraph(GraphState)

    workflow.add_node("retrieve_context", retrieve_context_node)
    workflow.add_node("save_user_message", save_user_message_node)
    workflow.add_node("brainstorm", brainstorm_node)

    workflow.add_edge(START, "retrieve_context")
    workflow.add_edge("retrieve_context", "save_user_message")
    workflow.add_edge("save_user_message", "brainstorm")
    workflow.add_edge("brainstorm", END)

    return workflow.compile(checkpointer=get_checkpointer())


def build_multimodal_graph():
    """Build and compile a graph for multimodal chat with attachments.

    Graph: START → retrieve_context → save_user_message → multimodal → END

    No intake_post or critique — multimodal uses the actual workflow step
    but doesn't run the self-critique loop (attachments make critique less reliable).
    """
    workflow = StateGraph(GraphState)

    workflow.add_node("retrieve_context", retrieve_context_node)
    workflow.add_node("save_user_message", save_user_message_node)
    workflow.add_node("multimodal", multimodal_node)

    workflow.add_edge(START, "retrieve_context")
    workflow.add_edge("retrieve_context", "save_user_message")
    workflow.add_edge("save_user_message", "multimodal")
    workflow.add_edge("multimodal", END)

    return workflow.compile(checkpointer=get_checkpointer())


# ── Lazy graph singletons ─────────────────────────────────────────────────
_workflow_graph = None
_brainstorm_graph = None
_multimodal_graph = None

def get_workflow_graph():
    """Get or build the singleton workflow graph."""
    global _workflow_graph
    if _workflow_graph is None:
        _workflow_graph = build_workflow_graph()
    return _workflow_graph

def get_brainstorm_graph():
    """Get or build the singleton brainstorm graph."""
    global _brainstorm_graph
    if _brainstorm_graph is None:
        _brainstorm_graph = build_brainstorm_graph()
    return _brainstorm_graph

def get_multimodal_graph():
    """Get or build the singleton multimodal graph."""
    global _multimodal_graph
    if _multimodal_graph is None:
        _multimodal_graph = build_multimodal_graph()
    return _multimodal_graph
