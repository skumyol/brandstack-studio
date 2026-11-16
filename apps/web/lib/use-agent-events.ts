"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { AgentEvent, replayEvents } from "@/lib/api";

/** Plain-language line for an agent event, or "" when it is internal noise. */
export function describeEvent(e: AgentEvent): string {
  const p = e.payload as Record<string, unknown>;
  switch (e.type) {
    case "source.process.done": { const n = Number(p.fragments || 0); return n ? `Finished reading a source (${n} passages indexed)` : "Finished reading a source"; }
    case "source.reprocess.done": return "Re-read the failed pages of a source";
    case "memory.curate.done": { const c = (p.committed as unknown[] | undefined)?.length || 0; return c ? `Project notes updated (${c} change${c === 1 ? "" : "s"})` : ""; }
    case "research.run.done": return `Research completed${p.findings ? `: ${p.findings} sourced finding${p.findings === 1 ? "" : "s"}` : ""}`;
    case "research.run.failed": return "Research could not be completed";
    case "task.approval_needed": return `Research proposed: ${String(p.objective || "")} — needs your approval`;
    case "artifact.stale": return "A deliverable may need revisiting after a decision changed";
    case "artifact.ready_for_review": return `“${String(p.title || "A draft")}” is ready for your review`;
    case "artifact.needs_attention": return `“${String(p.title || "A draft")}” has an unresolved concern`;
    case "artifact.approved": return `“${String(p.title || "A direction")}” approved`;
    case "artifact.generate.done": return "New draft directions are ready";
    case "source.process.failed": case "artifact.generate.failed": case "critique.run.failed": return "A background task failed — you can retry it from Items to review";
    default: return "";
  }
}

/**
 * Replays project agent events after the last seen id. Reconnect-safe: events
 * are persisted server-side, so a closed tab or sleeping laptop misses nothing.
 */
export function useAgentEvents(projectId: number, { intervalMs = 3000, onEvents }: { intervalMs?: number; onEvents?: (events: AgentEvent[]) => void } = {}) {
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [error, setError] = useState("");
  const last = useRef(-1);
  const cb = useRef(onEvents);
  cb.current = onEvents;
  const tick = useCallback(async () => {
    try {
      // First call establishes the cursor without replaying history into toasts.
      const { events: fresh, last_id } = await replayEvents(projectId, Math.max(last.current, 0));
      const initial = last.current < 0;
      last.current = last_id;
      setError("");
      if (fresh.length) {
        setEvents(prev => [...prev, ...fresh].slice(-100));
        if (!initial) cb.current?.(fresh);
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Could not check for updates."); }
  }, [projectId]);
  useEffect(() => {
    last.current = -1; setEvents([]);
    void tick();
    const id = window.setInterval(() => { if (document.visibilityState === "visible") void tick(); }, intervalMs);
    const onVis = () => { if (document.visibilityState === "visible") void tick(); };
    document.addEventListener("visibilitychange", onVis);
    return () => { window.clearInterval(id); document.removeEventListener("visibilitychange", onVis); };
  }, [projectId, intervalMs, tick]);
  return { events, error, refresh: tick };
}
