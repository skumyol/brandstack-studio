"""Capabilities are assigned by the application, never by model-generated arguments.

Extraction workers receive their inputs through fixed pipelines. Giving them
general search or mutation tools would broaden their evidence and authority.
"""
ROLE_TOOLS: dict[str, tuple[str, ...]] = {
    "conversation_agent": ("search_project", "file_read", "cross_project_search",
                           "web_search", "vision_analyze", "request_research"),
    "memory_curator": (),
    "source_analyst": ("vision_analyze",),
    "research_analyst": ("web_search",),
    "strategy_critic": ("search_project", "file_read"),
    "embedding": (),
}

ROLE_TOOL_GUIDANCE = {
    "conversation_agent": (
        "Use search_project when the supplied context does not answer a project question; use file_read with "
        "a returned output/source id for detail. Cross-project work is precedent, never evidence about this client. "
        "Use web_search for a focused current-fact lookup, with public, non-confidential query terms and source URLs. "
        "Use request_research for a broader investigation; it proposes a task awaiting user approval, not completed "
        "research. Use vision_analyze only for an image supplied by the user or project. Use existing evidence first; "
        "do not call tools just to appear thorough. Stop when the question is answered or the tool budget is reached."
    ),
    "memory_curator": "No callable tools. Extract only from the supplied latest user message and existing records.",
    "source_analyst": "Vision is supplied by the source pipeline. Do not search the web to fill missing source text.",
    "research_analyst": (
        "Web search is executed by the research pipeline within the task's allowed_tools and query budget. "
        "Plan public queries, then synthesise only the returned sources. No project mutation tools are available."
    ),
    "strategy_critic": (
        "Use search_project and file_read to check a specific claim when supplied evidence is insufficient. "
        "These are read-only, current-project tools. Missing external proof belongs in missing_evidence; "
        "do not perform web research, request jobs, or change accepted work."
    ),
}
