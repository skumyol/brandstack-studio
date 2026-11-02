"use client";
import { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, FileText } from "lucide-react";
import { NarrationPlayer } from "./NarrationPlayer";
import { MarkdownText } from "@/components/workspace/MarkdownText";
export type ClientSlide = { id?: number; output_document_id?: number | null; title: string; content: string; narration?: string };
export function Slideshow({ slides }: { slides: ClientSlide[] }) {
  const [index, setIndex] = useState(0);
  const activeIndex = Math.max(0, Math.min(index, slides.length - 1));
  const slide = slides[activeIndex];
  function move(delta: number) { setIndex(previous => Math.max(0, Math.min(slides.length-1, previous+delta))); }
  useEffect(() => { setIndex(previous => Math.max(0,Math.min(previous,slides.length-1))); }, [slides.length]);
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || (event.target instanceof Element && event.target.closest('input,textarea,select,button,a,[contenteditable="true"]'))) return;
      if (["ArrowRight","PageDown"," "].includes(event.key)) { event.preventDefault(); setIndex(previous => Math.min(slides.length-1,previous+1)); }
      if (["ArrowLeft","PageUp"].includes(event.key)) { event.preventDefault(); setIndex(previous => Math.max(0,previous-1)); }
      if (event.key === "Home") { event.preventDefault(); setIndex(0); }
      if (event.key === "End") { event.preventDefault(); setIndex(Math.max(0,slides.length-1)); }
    }
    window.addEventListener("keydown",onKey);
    return () => window.removeEventListener("keydown",onKey);
  },[slides.length]);
  if (!slide) return <div className="rounded-lg border border-dashed border-line bg-white p-8 text-ink sm:p-12"><FileText size={28} className="mb-5 text-accent" aria-hidden="true" /><h1 className="display-title text-4xl">Your presentation is taking shape.</h1><p className="mt-4 max-w-lg text-sm leading-6 text-muted">There are no shared directions yet. Return to the review to see the latest updates from your studio.</p></div>;
  return <section aria-label="Guided presentation" className="overflow-hidden rounded-lg border border-line bg-white text-ink">
    <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line px-6 py-5 sm:px-10"><span className="label">The direction</span><p role="status" className="text-xs tabular-nums text-muted">{activeIndex+1} of {slides.length}</p></div>
    <div className="px-6 py-8 sm:px-12 sm:py-12"><h1 className="display-title max-w-3xl break-words text-4xl sm:text-6xl">{slide.title}</h1><MarkdownText content={slide.content} className="client-prose mt-8 max-w-3xl text-base" /></div>
    <div className="border-t border-line bg-paper px-6 py-5 sm:px-10">
      <div className="flex flex-wrap items-center justify-between gap-4"><NarrationPlayer text={slide.narration || ""} /><div className="flex gap-3"><button className="studio-button-secondary" disabled={activeIndex===0} onClick={() => move(-1)}><ArrowLeft size={16} aria-hidden="true" />Previous</button><button className="studio-button" disabled={activeIndex===slides.length-1} onClick={() => move(1)}>Next<ArrowRight size={16} aria-hidden="true" /></button></div></div>
      {slide.narration && <details className="mt-5 text-sm"><summary className="min-h-11 py-3 text-muted">Read narration</summary><p className="max-w-3xl leading-7 text-muted">{slide.narration}</p></details>}
      <p className="mt-4 text-xs text-muted">Use the left and right arrow keys to move through the presentation.</p>
      <div role="progressbar" aria-label="Presentation progress" aria-valuemin={1} aria-valuemax={slides.length} aria-valuenow={activeIndex+1} className="mt-5 h-1 overflow-hidden rounded-full bg-line"><div className="h-full bg-accent" style={{width:`${(activeIndex+1)/slides.length*100}%`}} /></div>
    </div>
  </section>;
}
