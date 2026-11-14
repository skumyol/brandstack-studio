"use client";
import type { ReactNode } from "react";
import { AlertTriangle, Check, ChevronRight, Info, Search, Wrench } from "lucide-react";
import { cn, humanize } from "@/lib/utils";

/** Agent mark: initials in a rust ring, matching the workflow rail's current-step node. */
export function AgentAvatar({ label, active, className }: { label: string; active?: boolean; className?: string }) {
  const initials = label.split(/\s+/).filter(Boolean).slice(0, 2).map(word => word[0]?.toUpperCase()).join("") || "AI";
  return (
    <span aria-hidden="true" className={cn("flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 border-accent bg-paper text-xs font-semibold text-accent", active && "ring-4 ring-brand/20", className)}>{initials}</span>
  );
}

type Stage = { key: string; label: string };

/** Stages are inferred from the stream: context → (lookup) → draft → (improve). */
export function ThinkingStages({ hasContent, regenerating, toolCalls, status }: {
  hasContent: boolean; regenerating?: boolean; toolCalls?: { status: "running" | "done" }[]; status?: string;
}) {
  const usedTools = !!toolCalls?.length;
  const stages: Stage[] = [
    { key: "read", label: "Reading brief" },
    ...(usedTools ? [{ key: "lookup", label: "Looking up" }] : []),
    { key: "draft", label: "Drafting" },
    ...(regenerating ? [{ key: "improve", label: "Improving" }] : []),
  ];
  const current = regenerating ? stages.length - 1
    : hasContent ? stages.findIndex(stage => stage.key === "draft")
    : toolCalls?.some(call => call.status === "running") ? stages.findIndex(stage => stage.key === "lookup")
    : usedTools ? stages.findIndex(stage => stage.key === "draft")
    : 0;
  const fallback = status || (current === 0 ? "Reading the brief and saved outputs, then drafting…" : "");
  return (
    <div role="status" className="mt-1">
      <ol className="flex flex-wrap items-center gap-y-1 text-xs" aria-label="Response progress">
        {stages.map((stage, index) => {
          const done = index < current;
          const now = index === current;
          return (
            <li key={stage.key} aria-current={now ? "step" : undefined} className="flex items-center">
              {index > 0 && <span aria-hidden="true" className={cn("mx-2 h-0.5 w-5 rounded-full", done || now ? "bg-accent" : "bg-line")} />}
              <span className={cn("relative flex h-4 w-4 items-center justify-center rounded-full", done ? "bg-accent text-white" : now ? "border-2 border-accent bg-paper ring-4 ring-brand/20 motion-safe:animate-pulse" : "border border-control bg-paper")}>
                {done && <Check size={10} strokeWidth={3} aria-hidden="true" />}
              </span>
              <span className={cn("ml-1.5", now ? "font-medium text-ink" : "text-muted")}>{stage.label}</span>
            </li>
          );
        })}
      </ol>
      {fallback && <p className="mt-2 text-sm text-muted">{fallback}</p>}
    </div>
  );
}

type ToolCall = { tool: string; args: Record<string, unknown>; status: "running" | "done"; result?: string };

/** Tool trail: one row per call with status chip; args and result expand. */
export function ToolTrail({ calls }: { calls: ToolCall[] }) {
  const running = calls.some(call => call.status === "running");
  return (
    <details className="group mt-2 rounded-lg border border-line bg-white text-xs" open={running || undefined}>
      <summary className="flex min-h-10 cursor-pointer list-none items-center gap-2 px-3 text-muted [&::-webkit-details-marker]:hidden">
        <ChevronRight aria-hidden="true" className="h-3.5 w-3.5 transition-transform group-open:rotate-90" />
        <Wrench aria-hidden="true" className="h-3.5 w-3.5 text-accent" />
        <span className="font-medium text-ink">Used {calls.length} {calls.length === 1 ? "tool" : "tools"}</span>
        <span className="truncate">{calls.map(call => humanize(call.tool)).join(" · ")}</span>
      </summary>
      <ul className="divide-y divide-line border-t border-line">
        {calls.map((call, index) => {
          const args = Object.entries(call.args || {});
          return (
            <li key={index} className="flex items-start gap-3 px-3 py-2">
              <span aria-hidden="true" className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-stonepanel text-accent"><Search size={13} /></span>
              <div className="min-w-0 flex-1">
                <p className="flex items-center gap-2 font-medium text-ink">{humanize(call.tool)}
                  <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium", call.status === "running" ? "bg-amber-100 text-amber-800 motion-safe:animate-pulse" : "bg-accent/10 text-accent")}>{call.status === "running" ? "Running" : "Done"}</span>
                </p>
                {args.length > 0 && <p className="mt-0.5 break-words text-muted">{args.map(([key, value]) => `${humanize(key)}: ${String(value).slice(0, 60)}`).join(" · ")}</p>}
                {call.status === "done" && call.result && <p className="mt-1 line-clamp-3 break-words rounded bg-stonepanel/60 px-2 py-1 text-muted">{call.result}</p>}
              </div>
            </li>
          );
        })}
      </ul>
    </details>
  );
}

const noticeTones = {
  warn: { box: "border-amber-200 bg-amber-50 text-amber-900", Icon: AlertTriangle },
  info: { box: "border-accent/20 bg-stonepanel text-ink", Icon: Info },
} as const;

/** Inline notice for validation, critique and regeneration messages. */
export function Notice({ tone = "warn", title, children, className }: { tone?: keyof typeof noticeTones; title?: string; children?: ReactNode; className?: string }) {
  const { box, Icon } = noticeTones[tone];
  return (
    <div role="status" className={cn("mt-2 flex items-start gap-2 rounded-lg border px-3 py-2 text-xs leading-5", box, className)}>
      <Icon aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      <div className="min-w-0">{title && <p className="font-medium">{title}</p>}{children}</div>
    </div>
  );
}
