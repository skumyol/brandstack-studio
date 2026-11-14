"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, formatDue, WorkFeed } from "@/lib/api";
import { ClipboardList, MessageSquareText } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogTrigger } from "@/components/ui/dialog";

/** Cross-project planning view: my steps, anything due this week, and new client feedback. */
export function MyWork() {
  const [feed, setFeed] = useState<WorkFeed | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api<WorkFeed>("/work").then(f => {
      if (cancelled) return;
      // Treat anything that isn't a well-formed feed as "nothing to show" rather than crashing the dashboard.
      if (f && Array.isArray(f.steps) && Array.isArray(f.feedback)) setFeed(f); else setFailed(true);
    }).catch(() => { if (!cancelled) setFailed(true); });
    return () => { cancelled = true; };
  }, []);

  if (failed || !feed || (feed.steps.length === 0 && feed.feedback.length === 0)) return null;
  const overdue = feed.steps.filter(step => step.overdue).length;
  const feedbackCount = feed.feedback.reduce((count, item) => count + item.open, 0);
  const stepCount = `${feed.steps.length} ${feed.steps.length === 1 ? "step" : "steps"}`;

  return (
    <Dialog>
      <DialogTrigger asChild><button className="studio-button-secondary relative min-w-11 px-3" aria-label={`My work, ${stepCount}, ${overdue} overdue, ${feedbackCount} open feedback`} title={`${stepCount} · ${overdue} overdue · ${feedbackCount} open feedback`}><ClipboardList size={16}/><span className="hidden sm:inline">My work</span>{overdue > 0 ? <><span className="hidden rounded bg-red-50 px-1.5 py-0.5 text-xs text-red-700 sm:inline">{overdue} overdue</span><span className="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-red-700 sm:hidden" aria-hidden="true"/></> : <span className="hidden text-xs tabular-nums text-muted sm:inline">{feed.steps.length + feedbackCount}</span>}</button></DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-3xl">
        <DialogHeader><DialogTitle>My work</DialogTitle><DialogDescription>{stepCount} · {overdue} overdue · {feedbackCount} open feedback items</DialogDescription></DialogHeader>
    <section aria-label="My work" className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <div>
        <div className="mb-3 flex items-baseline justify-between gap-3">
          <h2 className="text-sm font-medium">Assigned and upcoming steps</h2>
        </div>
        {feed.steps.length === 0 ? (
          <p className="rounded-lg border border-dashed border-line p-4 text-sm text-muted">Nothing assigned or due this week. Set owners and due dates from each project's process panel.</p>
        ) : (
          <ul className="divide-y divide-line rounded-lg border border-line bg-white">
            {feed.steps.map(item => (
              <li key={`${item.project_id}-${item.step_key}`}>
                <Link href={`/projects/${item.project_id}?step=${item.step_key}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 text-sm hover:bg-stonepanel/50">
                  <span className="min-w-0 basis-full sm:basis-0 sm:flex-1">
                    <span className="font-medium">{item.label}</span>
                    <span className="ml-2 text-muted">{item.project_name}</span>
                  </span>
                  <span className="text-xs text-muted">{item.mine ? "You" : item.assignee_name || "Unassigned"}</span>
                  {item.due_date && (
                    <span className={`rounded-full px-2 py-0.5 text-xs ${item.overdue ? "bg-red-50 text-red-700" : item.due_soon ? "bg-amber-50 text-amber-900" : "bg-stonepanel text-muted"}`}>
                      {formatDue(item.due_date, feed.today)}
                    </span>
                  )}
                  <span className="text-xs text-muted">{item.status === "in_progress" ? "In progress" : item.status === "active" ? "Current step" : "Upcoming"}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div>
        <div className="mb-3 flex items-baseline justify-between gap-3">
          <h2 className="text-sm font-medium">Client feedback</h2>
          <span className="text-xs text-muted">Open items</span>
        </div>
        {feed.feedback.length === 0 ? (
          <p className="rounded-lg border border-dashed border-line p-4 text-sm text-muted">No open client feedback.</p>
        ) : (
          <ul className="space-y-2">
            {feed.feedback.map(f => (
              <li key={f.project_id}>
                <Link href={`/projects/${f.project_id}`} className="flex items-center gap-3 rounded-lg border border-line bg-white px-4 py-3 text-sm hover:border-accent">
                  <MessageSquareText size={16} aria-hidden="true" className="shrink-0 text-accent" />
                  <span className="min-w-0 flex-1 truncate">{f.project_name}</span>
                  <span className="rounded-full bg-accent/15 px-2 py-0.5 text-xs font-medium tabular-nums">{f.open} open</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
      </DialogContent>
    </Dialog>
  );
}
