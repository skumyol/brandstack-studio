"""
Context retrieval service for RAG-like project context assembly.

Retrieves and organizes all available context for a project:
- Project brief
- Chat history (recent conversation, filtered by thread)
- Step summaries for completed steps (compact, not full outputs)
- Full outputs for the active step only
- Brainstorm context
- Decision log
- Feedback items
- Source materials

Uses a token budget to prevent context window overflow.
Priority order: brief → step summaries → active step outputs → chat history → brainstorm → decisions → feedback → sources.

Also supports cross-project search across all of a user's projects.
"""
import logging
import math
from sqlalchemy.orm import Session
from app.models import (
    ChatMessage, DocumentChunk, OutputDocument, Project, ProjectBrief,
    DecisionLog, FeedbackItem, SourceMaterial, User, WorkflowStep,
)

log = logging.getLogger("brandstack")

# Lazy-load tiktoken (optional dependency — falls back to char estimate)
_encoder = None

def _count_tokens(text: str) -> int:
    global _encoder
    if _encoder is None:
        try:
            import tiktoken
            _encoder = tiktoken.get_encoding("cl100k_base")
        except Exception:
            _encoder = False
    if _encoder:
        return len(_encoder.encode(text))
    # Fallback: ~4 chars per token
    return len(text) // 4


def _get_completed_steps(db: Session, project_id: int) -> set[str]:
    rows = db.query(WorkflowStep).filter(
        WorkflowStep.project_id == project_id,
        WorkflowStep.status == "completed",
    ).all()
    return {r.step_key for r in rows}


def select_chat_history(
    messages: list[dict],
    current_message: str,
    max_tokens: int = 6000,
    always_keep_recent: int = 4,
    current_step: str = "",
) -> list[dict]:
    """Select the most relevant chat history messages within a token budget.

    Strategy: recency-weighted relevance scoring.
    1. Always include the most recent N messages (typically last 2 turns).
    2. For older messages, score by:
       - Recency decay (exponential, half-life ~10 messages)
       - Keyword overlap with current user message
       - Step-match bonus (message workflow_step matches current step)
       - Length penalty (very short messages get lower priority)
    3. Greedily select by score until token budget is exhausted.
    4. Return in chronological order.
    """
    if not messages:
        return []

    # Always keep the most recent messages
    recent = messages[-always_keep_recent:]
    older = messages[:-always_keep_recent] if len(messages) > always_keep_recent else []

    if not older:
        return list(recent)

    # Token counting
    def _msg_tokens(msg: dict) -> int:
        return _count_tokens(msg.get("content", ""))

    # Calculate tokens used by always-kept recent messages
    recent_tokens = sum(_msg_tokens(m) for m in recent)
    remaining_budget = max_tokens - recent_tokens

    if remaining_budget <= 0:
        return list(recent)

    # Keyword extraction from current message
    current_words = set(w.lower().strip(".,!?;:\"'()[]{}") for w in current_message.split() if len(w) >= 3)

    # Score older messages
    total_older = len(older)
    scored: list[tuple[float, int, dict]] = []
    for i, msg in enumerate(older):
        # Recency: index 0 = oldest, so recency = i / (total - 1)
        recency = i / max(total_older - 1, 1)
        recency_score = math.exp(-3.0 * (1.0 - recency))  # exponential decay

        # Keyword overlap
        msg_words = set(w.lower().strip(".,!?;:\"'()[]{}") for w in msg.get("content", "").split() if len(w) >= 3)
        overlap = len(current_words & msg_words)
        keyword_score = min(overlap / max(len(current_words), 1), 1.0) if current_words else 0.0

        # Step match bonus
        step_score = 0.0
        msg_step = msg.get("workflow_step", "")
        if msg_step and current_step and msg_step == current_step:
            step_score = 0.3

        # Length penalty (very short messages are less useful)
        content_len = len(msg.get("content", ""))
        length_score = min(content_len / 200.0, 1.0)

        # Combined score
        score = (recency_score * 0.4) + (keyword_score * 0.3) + (step_score * 0.15) + (length_score * 0.15)
        scored.append((score, i, msg))

    # Sort by score descending
    scored.sort(key=lambda x: x[0], reverse=True)

    # Greedily select within token budget
    selected_indices: set[int] = set()
    selected_tokens = 0
    for score, idx, msg in scored:
        if score < 0.01:
            break
        msg_tokens = _msg_tokens(msg)
        if selected_tokens + msg_tokens > remaining_budget:
            continue
        selected_indices.add(idx)
        selected_tokens += msg_tokens

    # Reconstruct in chronological order: selected older + recent
    result = [older[i] for i in range(len(older)) if i in selected_indices]
    result.extend(recent)
    return result


def retrieve_project_context(
    db: Session,
    project: Project,
    workflow_step: str = "",
    thread_id: int = 0,
    current_message: str = "",
    max_chat_messages: int = 15,
    max_outputs_per_step: int = 3,
    max_brainstorm: int = 3,
    max_decisions: int = 10,
    max_feedback: int = 10,
    max_sources: int = 5,
    token_budget: int = 24000,
) -> dict:
    """
    Retrieve all context for a project, organized by type.
    Uses a token budget to prevent context window overflow.

    For completed steps, uses the step summary (compact) instead of full outputs.
    For the active step, includes full output documents.

    Returns a dict with keys: brief, chat_history, outputs, brainstorm_context,
    decisions, feedback, sources.
    """
    completed_steps = _get_completed_steps(db, project.id)

    # Brief
    brief_text = ""
    if project.brief and project.brief.content_markdown:
        brief_text = project.brief.content_markdown

    # Chat history (exclude brainstorm agent messages — those are separate)
    chat_query = db.query(ChatMessage).filter(
        ChatMessage.project_id == project.id,
        ChatMessage.agent != "brainstorm",
    )
    if thread_id:
        chat_query = chat_query.filter(ChatMessage.thread_id == thread_id)
    elif workflow_step:
        chat_query = chat_query.filter(ChatMessage.workflow_step == workflow_step)

    # Fetch up to 100 messages for smart selection (was naive limit of 15)
    chat_rows = chat_query.order_by(ChatMessage.created_at.desc()).limit(100).all()
    chat_rows.reverse()  # chronological order
    all_chat_history = [
        {"role": r.role, "content": r.content, "workflow_step": r.workflow_step}
        for r in chat_rows
    ]

    # Smart selection: recency-weighted relevance within token budget
    chat_history = select_chat_history(
        all_chat_history,
        current_message=current_message,
        max_tokens=6000,
        always_keep_recent=4,
        current_step=workflow_step,
    )

    # If new/short thread, inject prior step summaries instead of cross-step message dump
    if len(chat_history) < 3 and workflow_step:
        # Find the most recent completed step (excluding current) and use its summary
        prior_summaries = db.query(OutputDocument).filter(
            OutputDocument.project_id == project.id,
            OutputDocument.output_type.like("%_summary"),
        ).order_by(OutputDocument.updated_at.desc()).limit(3).all()

        if prior_summaries:
            summary_text = "\n\n".join([
                f"### Summary: {o.title}\n{o.content_markdown[:1500]}"
                for o in prior_summaries
            ])
            # Inject as a system-level context message at the start of history
            chat_history = [{"role": "system", "content": f"Context from previous workflow steps:\n{summary_text}"}] + chat_history
        elif thread_id:
            # Thread was cleared or is new — don't pull other threads' messages.
            # Start fresh with just brief + outputs context (no conversation history).
            pass
        else:
            # No thread_id specified and no summaries — fall back to recent messages across all steps
            all_chat = db.query(ChatMessage).filter(
                ChatMessage.project_id == project.id,
                ChatMessage.agent != "brainstorm",
            ).order_by(ChatMessage.created_at.desc()).limit(max_chat_messages).all()
            all_chat.reverse()
            chat_history = [{"role": r.role, "content": r.content} for r in all_chat]

    # Outputs — split into summaries (for completed steps) and full (for active step)
    all_outputs = db.query(OutputDocument).filter(
        OutputDocument.project_id == project.id,
        OutputDocument.output_type != "brainstorm_context",
    ).order_by(OutputDocument.updated_at.desc()).all()

    # Group by output_type
    outputs_by_type: dict[str, list[OutputDocument]] = {}
    for o in all_outputs:
        outputs_by_type.setdefault(o.output_type, []).append(o)

    output_sections: list[str] = []

    # 1. Active step: full outputs
    if workflow_step:
        step_outputs = outputs_by_type.pop(workflow_step, [])
        # Exclude the summary for the active step — we want full outputs
        step_outputs = [o for o in step_outputs if o.output_type != f"{workflow_step}_summary"]
        for o in step_outputs[:max_outputs_per_step]:
            # Use chunk-based retrieval if chunks exist, else fall back to truncation
            from app.services.embedding_service import get_relevant_chunks
            chunks = get_relevant_chunks(db, project.id, current_message, source_type="output", source_id=o.id, max_chunks=3, max_chars=2000) if current_message else []
            if chunks:
                output_sections.append(f"### {o.title} ({o.output_type}, {o.status})\n" + "\n...\n".join(chunks))
            else:
                output_sections.append(f"### {o.title} ({o.output_type}, {o.status})\n{o.content_markdown[:2000]}")

    # 2. Completed steps: use summaries only (compact)
    for step_key in completed_steps:
        if step_key == workflow_step:
            continue  # already handled above
        summary_type = f"{step_key}_summary"
        summary_outputs = outputs_by_type.pop(summary_type, [])
        if summary_outputs:
            o = summary_outputs[0]  # just the latest summary
            output_sections.append(f"### Step Summary: {step_key}\n{o.content_markdown[:1500]}")
        else:
            # No summary exists — fall back to first output for this step
            step_outputs = outputs_by_type.pop(step_key, [])
            if step_outputs:
                o = step_outputs[0]
                output_sections.append(f"### {o.title} ({o.output_type}, {o.status})\n{o.content_markdown[:800]}")

    # 3. Remaining outputs (non-completed steps without summaries) — include briefly
    for otype, olist in sorted(outputs_by_type.items()):
        if otype.endswith("_summary"):
            continue  # already handled via completed steps
        for o in olist[:1]:  # just the most recent per type
            output_sections.append(f"### {o.title} ({o.output_type}, {o.status})\n{o.content_markdown[:500]}")

    outputs_text = "\n\n".join(output_sections)

    # Brainstorm context
    brainstorm_rows = db.query(OutputDocument).filter(
        OutputDocument.project_id == project.id,
        OutputDocument.output_type == "brainstorm_context",
    ).order_by(OutputDocument.updated_at.desc()).limit(max_brainstorm).all()
    brainstorm_text = "\n\n".join([f"## {o.title}\n{o.content_markdown[:3000]}" for o in brainstorm_rows])

    # Decision log
    decisions = db.query(DecisionLog).filter(
        DecisionLog.project_id == project.id,
    ).order_by(DecisionLog.created_at.desc()).limit(max_decisions).all()
    decisions_text = "\n".join([f"- **{d.decision}**: {d.rationale}" for d in decisions]) if decisions else ""

    # Feedback items
    feedback = db.query(FeedbackItem).filter(
        FeedbackItem.project_id == project.id,
    ).order_by(FeedbackItem.created_at.desc()).limit(max_feedback).all()
    feedback_text = "\n".join([f"- [{f.severity}] {f.stakeholder}: {f.feedback_text}" for f in feedback]) if feedback else ""

    # Source materials
    sources = db.query(SourceMaterial).filter(
        SourceMaterial.project_id == project.id,
    ).order_by(SourceMaterial.created_at.desc()).limit(max_sources).all()
    # Use chunk-based retrieval for source materials if chunks exist
    from app.services.embedding_service import get_relevant_chunks
    sources_text = ""
    if sources:
        source_sections = []
        for s in sources:
            chunks = get_relevant_chunks(db, project.id, current_message, source_type="source_material", source_id=s.id, max_chunks=3, max_chars=2000) if current_message else []
            if chunks:
                source_sections.append(f"## {s.title} ({s.source_type})\n" + "\n...\n".join(chunks))
            else:
                source_sections.append(f"## {s.title} ({s.source_type})\n{s.content[:2000]}")
        sources_text = "\n\n".join(source_sections)
        try:
            from app.services.source_pipeline import source_status
            pending = [x.title for x in sources if source_status(db, x.id)["state"] in {"processing", "pending"}
                       and x.source_type in {"pdf", "image"}]
            if pending:
                sources_text += ("\n\nNOTE: still being processed (OCR/analysis not finished), so the content above may be "
                                 "incomplete - tell the user if they ask about these: " + ", ".join(pending))
        except Exception as e:  # noqa: BLE001
            log.warning(f"Source status unavailable: {e}")

    knowledge_text = ""
    try:
        from app.services.knowledge import context_block
        knowledge_text = context_block(db, project.id)
    except Exception as e:  # knowledge must never break chat
        log.warning(f"Knowledge context unavailable: {e}")

    return {
        "brief": brief_text,
        "knowledge": knowledge_text,
        "chat_history": chat_history,
        "outputs": outputs_text,
        "brainstorm_context": brainstorm_text,
        "decisions": decisions_text,
        "feedback": feedback_text,
        "sources": sources_text,
    }


async def search_cross_project(
    db: Session,
    user: User,
    query: str,
    limit: int = 10,
) -> list[dict]:
    """
    Search across all of a user's projects for outputs matching the query.

    Tries semantic search (embedding-based) first, falls back to ILIKE keyword matching.
    Returns list of {project_name, project_id, output_type, title, excerpt, score}.
    """
    # Try semantic search first
    try:
        from app.services.embedding_service import semantic_search
        results = await semantic_search(db, user, query, limit)
        if results:
            return results
    except Exception as e:
        log.debug(f"Semantic search unavailable, falling back to ILIKE: {e}")

    # Fall back to ILIKE keyword matching
    keywords = [k.strip().lower() for k in query.split() if len(k.strip()) >= 3]
    if not keywords:
        return []

    # Get all user's project IDs
    from app.deps import visible_projects
    projects = visible_projects(db, user).all()
    project_ids = [p.id for p in projects]
    project_map = {p.id: p for p in projects}

    # Search outputs
    outputs_q = db.query(OutputDocument).filter(
        OutputDocument.project_id.in_(project_ids),
    )

    # Build OR conditions for each keyword
    results: list[dict] = []
    for o in outputs_q.all():
        text = (o.title + " " + o.content_markdown).lower()
        score = sum(1 for kw in keywords if kw in text)
        if score == 0:
            continue
        project = project_map.get(o.project_id)
        if not project:
            continue
        # Find excerpt around first keyword match
        excerpt = ""
        content_lower = o.content_markdown.lower()
        first_match = min(
            (content_lower.find(kw) for kw in keywords if kw in content_lower),
            default=-1,
        )
        if first_match >= 0:
            start = max(0, first_match - 100)
            end = min(len(o.content_markdown), first_match + 200)
            excerpt = ("..." if start > 0 else "") + o.content_markdown[start:end] + ("..." if end < len(o.content_markdown) else "")
        else:
            excerpt = o.content_markdown[:200] + "..."

        results.append({
            "project_name": project.name,
            "project_id": project.id,
            "output_type": o.output_type,
            "title": o.title,
            "excerpt": excerpt,
            "score": score,
        })

    # Sort by score desc, then by recency
    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:limit]


KNOWLEDGE_GUIDANCE = (
    "Authoritative state of the project, most reliable first. CONFIRMED and DECISION items are settled: do not "
    "re-ask them and do not contradict them. STATED items are the user's own words; INFERRED / SOURCE items are "
    "provisional, so say so when you rely on them. Items under OPEN are unconfirmed proposals or conflicts: raise "
    "them with the user in the conversation (briefly, when relevant) instead of assuming either side. If the user "
    "changes direction, acknowledge it as a revision of the earlier position."
)


def context_to_prompt_sections(ctx: dict, token_budget: int = 24000) -> str:
    """
    Convert retrieved context dict into a single text block
    suitable for inclusion in an AI prompt.

    Uses a token budget to prevent context window overflow.
    Fills by priority: brief → outputs → brainstorm → decisions → feedback → sources.
    Drops lowest-priority sections first when budget is tight.
    """
    sections = [
        ("knowledge",          f"## Project Knowledge\n{KNOWLEDGE_GUIDANCE}\n{ctx.get('knowledge', '')}"),
        ("brief",              f"## Project Brief\n{ctx['brief']}"),
        ("outputs",            f"## Saved Outputs (organized by workflow step)\n{ctx['outputs']}"),
        ("brainstorm_context", f"## Brainstorm Context\n{ctx['brainstorm_context']}"),
        ("decisions",          f"## Decision Log\n{ctx['decisions']}"),
        ("feedback",           f"## Feedback\n{ctx['feedback']}"),
        ("sources",            f"## Source Materials\n{ctx['sources']}"),
    ]

    # First pass: measure each section
    measured = []
    for key, text in sections:
        if not ctx.get(key):
            continue
        tokens = _count_tokens(text)
        measured.append((key, text, tokens))

    total_tokens = sum(t for _, _, t in measured)

    if total_tokens <= token_budget:
        return "\n\n".join(text for _, text, _ in measured) if measured else "No additional context available."

    # Over budget — truncate from the bottom (lowest priority)
    log.info(f"Context over budget: {total_tokens} > {token_budget}, truncating low-priority sections")

    # Keep brief + outputs no matter what; truncate others
    must_keep = {"knowledge", "brief", "outputs"}
    kept = []
    remaining_budget = token_budget

    for key, text, tokens in measured:
        if key in must_keep:
            kept.append((key, text, tokens))
            remaining_budget -= tokens

    for key, text, tokens in measured:
        if key in must_keep:
            continue
        if tokens <= remaining_budget:
            kept.append((key, text, tokens))
            remaining_budget -= tokens
        else:
            # Truncate this section to fit
            if remaining_budget > 200:  # only include if meaningful space left
                # Rough truncation: keep first N chars proportional to remaining budget
                ratio = remaining_budget / tokens
                keep_chars = int(len(text) * ratio)
                truncated = text[:keep_chars] + "\n...[truncated]"
                kept.append((key, truncated, _count_tokens(truncated)))
            break

    return "\n\n".join(text for _, text, _ in kept) if kept else "No additional context available."
