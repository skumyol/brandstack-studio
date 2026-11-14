"use client";

// Presentation adapted from Vercel AI Elements (Apache-2.0):
// https://github.com/vercel/ai-elements/blob/main/packages/elements/src/prompt-input.tsx
// BrandStack owns draft, upload and SSE state. This form deliberately never resets it.
import type { ComponentProps } from "react";
import { ArrowUp, Square } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function PromptInput({ className, onSubmit, ...props }: Omit<ComponentProps<"form">, "onSubmit"> & { onSubmit: () => void }) {
  return <form className={cn("prompt-input", className)} onSubmit={event => { event.preventDefault(); onSubmit(); }} {...props} />;
}

export function PromptInputTextarea({ className, onKeyDown, ...props }: ComponentProps<"textarea">) {
  return <textarea className={cn("prompt-input-textarea", className)} rows={2} onKeyDown={event => {
    onKeyDown?.(event);
    if (!event.defaultPrevented && event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing && event.nativeEvent.keyCode !== 229) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }} {...props} />;
}

export function PromptInputFooter({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("flex min-h-12 items-center justify-between gap-2 px-2 pb-2", className)} {...props} />;
}

export function PromptInputTools({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("flex min-w-0 flex-wrap items-center gap-1", className)} {...props} />;
}

export function PromptInputButton({ className, ...props }: ComponentProps<typeof Button>) {
  return <Button type="button" variant="ghost" size="sm" className={cn("min-h-10 gap-2 text-muted", className)} {...props} />;
}

export function PromptInputSubmit({ streaming, onStop, disabled }: { streaming: boolean; onStop: () => void; disabled?: boolean }) {
  return <Button type={streaming ? "button" : "submit"} onClick={streaming ? onStop : undefined} disabled={!streaming && disabled} className="min-h-10 shrink-0 gap-2 px-4" aria-label={streaming ? "Stop" : "Send"}>
    {streaming ? <Square size={14} aria-hidden="true" /> : <ArrowUp size={16} aria-hidden="true" />}
    {streaming ? "Stop" : "Send"}
  </Button>;
}
