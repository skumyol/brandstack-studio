"use client";

import type { ReactNode } from "react";
import { Settings2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

export function ChatPreferences({ children, disabled = false }: { children: ReactNode; disabled?: boolean }) {
  return <Popover>
    <PopoverTrigger asChild><Button variant="ghost" size="sm" disabled={disabled} aria-label="AI options" title="AI options" className="h-9 min-h-9 w-11 shrink-0 gap-2 px-2 text-muted sm:w-auto sm:px-3"><Settings2 size={15} aria-hidden="true" /><span className="hidden sm:inline">AI options</span></Button></PopoverTrigger>
    <PopoverContent align="end" className="w-[min(340px,calc(100vw-32px))] space-y-4 p-4" aria-label="AI options">
      <div><h2 className="text-sm font-semibold">AI options</h2><p className="mt-1 text-xs leading-5 text-muted">Auto follows the current task. Choose a model or specialist when you need one.</p></div>
      {children}
    </PopoverContent>
  </Popover>;
}
