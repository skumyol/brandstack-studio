"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, formatDue, WorkFeed } from "@/lib/api";
import { MessageSquareText } from "lucide-react";

/** Cross-project planning view: my steps, anything due this week, and new client feedback. */
export function MyWork() {
  const [feed, setFeed] = useState<WorkFeed | null>(null);
  const [failed, setFailed] = useState(false);
  const [showAll, setShowAll] = useState(false);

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
  const steps = showAll ? feed.steps : feed.steps.slice(0, 6);

  return (
    <section aria-labelledby="my-work-title" className="mb-10 grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <div>
        <div className="mb-3 flex items-baseline justify-between gap-3">
          <h2 id="my-work-title" className="text-lg font-medium">My work</h2>
          <span className="text-xs text-muted">Your steps, and anything due in the next 7 days</span>
        </div>
        {feed.steps.length === 0 ? (
          <p className="rounded-lg border border-dashed border-line p-4 text-sm text-muted">Nothing assigned or due this week. Set owners and due dates from each project's process panel.</p>
        ) : (
          <ul className="divide-y divide-line rounded-lg border border-line bg-white">
            {steps.map(item => (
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
        {feed.steps.length > 6 && (
          <button className="mt-2 text-xs text-muted underline hover:text-ink" onClick={() => setShowAll(v => !v)}>
            {showAll ? "Show fewer" : `Show all ${feed.steps.length}`}
          </button>
        )}
      </div>
      <div>
        <div className="mb-3 flex items-baseline justify-between gap-3">
          <h2 className="text-lg font-medium">Client feedback</h2>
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
  );
}
