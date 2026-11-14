import type { ComponentProps, ReactNode } from "react";
import { cn } from "@/lib/utils";

/** One card language for Outputs, Sources, Decisions: icon + title + meta + badge, quiet hover. */
export function Card({ className, interactive, ...props }: ComponentProps<"div"> & { interactive?: boolean }) {
  return <div className={cn("rounded-lg border border-line bg-white transition-colors", interactive && "hover:border-accent/50 hover:bg-[#FAFCF8]", className)} {...props} />;
}

export function CardHeader({ icon, title, meta, badge, actions, className }: {
  icon?: ReactNode; title: ReactNode; meta?: ReactNode; badge?: ReactNode; actions?: ReactNode; className?: string;
}) {
  return (
    <div className={cn("flex items-start gap-3", className)}>
      {icon && <span aria-hidden="true" className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-stonepanel text-accent">{icon}</span>}
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2"><p className="min-w-0 break-words text-sm font-medium leading-5">{title}</p>{badge}</div>
        {meta && <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">{meta}</div>}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-1">{actions}</div>}
    </div>
  );
}

const tones = {
  neutral: "bg-stonepanel text-muted",
  accent: "bg-accent/10 text-accent",
  success: "bg-ink text-paper",
  warn: "bg-amber-100 text-amber-800",
  danger: "bg-red-100 text-red-700",
} as const;

export function Badge({ tone = "neutral", className, ...props }: ComponentProps<"span"> & { tone?: keyof typeof tones }) {
  return <span className={cn("inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium", tones[tone], className)} {...props} />;
}
