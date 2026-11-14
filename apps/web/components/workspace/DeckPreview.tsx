"use client";
import { humanize } from "@/lib/utils";
import { useEffect, useState, useRef } from "react";
import { api } from "@/lib/api";
import { PanelsTopLeft } from "lucide-react";

type Slide = {
  slide_type?: string;
  type?: string;
  title: string;
  subtitle?: string;
  body?: string;
  layout?: string;
  bullets?: string[];
};

type DeckJSON = {
  document_type: string;
  project?: string;
  page_size?: string;
  style?: Record<string, unknown>;
  slides: Slide[];
};

export function DeckPreview({ projectId, compact = false }: { projectId: number; compact?: boolean }) {
  const [error, setError] = useState("");
  const [confirmClose, setConfirmClose] = useState(false);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const pending = useRef(false);
  const [deck, setDeck] = useState<DeckJSON | null>(null);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [dirty, setDirty] = useState(false);
  const dragOverIndex = useRef<number | null>(null);

  useEffect(() => {
    if (!open) return;
    const element = dialogRef.current;
    const scroll = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    element?.showModal();
    return () => { element?.close(); document.body.style.overflow = scroll; triggerRef.current?.focus(); };
  }, [open]);
  function closePreview() {
    if (dirty) setConfirmClose(true);
    else setOpen(false);
  }

  async function loadDeck() {
    if (pending.current) return;
    pending.current = true;
    setError("");
    setConfirmClose(false);
    setLoading(true);
    try {
      const d = await api<DeckJSON>(`/projects/${projectId}/exports/deck-json`, { method: "POST" });
      setDeck(d);
      setOpen(true);
      setDirty(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the deck. Try again.");
    } finally { pending.current = false; setLoading(false); }
  }

  function updateSlide(index: number, field: keyof Slide, value: any) {
    if (!deck) return;
    const slides = [...deck.slides];
    slides[index] = { ...slides[index], [field]: value };
    setDeck({ ...deck, slides });
    setDirty(true);
  }

  function updateBullet(slideIndex: number, bulletIndex: number, value: string) {
    if (!deck) return;
    const slides = [...deck.slides];
    const bullets = [...(slides[slideIndex].bullets || [])];
    bullets[bulletIndex] = value;
    slides[slideIndex] = { ...slides[slideIndex], bullets };
    setDeck({ ...deck, slides });
    setDirty(true);
  }

  function addBullet(slideIndex: number) {
    if (!deck) return;
    const slides = [...deck.slides];
    const bullets = [...(slides[slideIndex].bullets || []), ""];
    slides[slideIndex] = { ...slides[slideIndex], bullets };
    setDeck({ ...deck, slides });
    setDirty(true);
  }

  function removeBullet(slideIndex: number, bulletIndex: number) {
    if (!deck) return;
    const slides = [...deck.slides];
    const bullets = (slides[slideIndex].bullets || []).filter((_, i) => i !== bulletIndex);
    slides[slideIndex] = { ...slides[slideIndex], bullets };
    setDeck({ ...deck, slides });
    setDirty(true);
  }

  function moveSlide(from: number, to: number) {
    if (!deck) return;
    const slides = [...deck.slides];
    const [moved] = slides.splice(from, 1);
    slides.splice(to, 0, moved);
    setDeck({ ...deck, slides });
    setDirty(true);
  }

  function handleDragStart(index: number) {
    setDragIndex(index);
  }

  function handleDragOver(e: React.DragEvent, index: number) {
    e.preventDefault();
    dragOverIndex.current = index;
  }

  function handleDrop() {
    if (dragIndex !== null && dragOverIndex.current !== null && dragIndex !== dragOverIndex.current) {
      moveSlide(dragIndex, dragOverIndex.current);
    }
    setDragIndex(null);
    dragOverIndex.current = null;
  }

  function downloadDeck() {
    if (!deck) return;
    const text = JSON.stringify(deck, null, 2);
    const blob = new Blob([text], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = "brandstack_deck.json"; a.click();
    URL.revokeObjectURL(url);
    setDirty(false);
    setConfirmClose(false);
  }

  if (!open) {
    return (
      <div className="max-w-[240px] shrink-0 text-right"><button aria-label="Preview deck" className="studio-button-secondary gap-2 whitespace-nowrap px-3 text-xs" ref={triggerRef} onClick={loadDeck} disabled={loading}>
        {loading ? "Loading…" : <><PanelsTopLeft size={16} aria-hidden="true"/><span className={compact ? "hidden sm:inline" : ""}>Preview deck</span></>}
      </button>{error && <p role="alert" className="mt-2 text-xs text-red-700">{error}</p>}</div>
    );
  }

  return (
    <dialog ref={dialogRef} aria-label="Deck preview" onCancel={e => { e.preventDefault(); closePreview(); }} className="fixed inset-0 m-0 h-dvh max-h-none w-screen max-w-none flex-col bg-ink text-paper open:flex" onClick={e => { if (e.target === e.currentTarget) closePreview(); }}>
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 text-paper" onClick={e => e.stopPropagation()}>
        <div className="flex items-center gap-3">
          <div className="label text-paper/60">Deck preview</div>
          <button
            className={`rounded-full px-2.5 py-0.5 text-xs transition ${editMode ? "bg-accent text-white" : "bg-white/10 text-paper/70 hover:bg-white/20"}`}
            onClick={() => setEditMode(!editMode)}
          >
            {editMode ? "Editing" : "Edit"}
          </button>
          {dirty && <span className="text-xs text-amber-400">Local edits</span>}
        </div>
        <div className="flex items-center gap-3">
          <button className="text-xs text-paper/60 hover:text-paper" onClick={downloadDeck} disabled={!deck}>Download JSON</button>
          <button className="text-paper/80 hover:text-paper" onClick={closePreview}>Close</button>
        </div>
      </div>
      {confirmClose && <div className="flex flex-wrap items-center gap-3 bg-paper px-5 py-3 text-sm text-ink"><p>Download JSON to keep your edits before closing.</p><button className="studio-button-secondary gap-2 px-3" onClick={() => setConfirmClose(false)}>Keep editing</button><button className="studio-button" onClick={downloadDeck}>Download JSON</button><button className="text-red-700 underline" onClick={() => { setConfirmClose(false); setOpen(false); }}>Discard edits</button></div>}
      <p className="px-5 pb-4 text-xs text-paper/70">Preview edits are local to this view. Download JSON to keep them.</p>
      <div className="flex-1 overflow-auto px-6 pb-8" onClick={e => e.stopPropagation()}>
        <div className="mx-auto max-w-4xl space-y-6">
          {deck?.slides.map((slide, i) => (
            <div
              key={i}
              className={`flex min-h-[260px] flex-col justify-center rounded-lg bg-paper p-6 text-ink sm:min-h-[420px] sm:p-12 shadow-2xl ${editMode ? "cursor-move ring-1 ring-accent/30" : ""} ${dragIndex === i ? "opacity-50" : ""}`}
              draggable={editMode}
              onDragStart={() => editMode && handleDragStart(i)}
              onDragOver={(e) => editMode && handleDragOver(e, i)}
              onDrop={() => editMode && handleDrop()}
            >
              <div className="text-xs uppercase tracking-[0.2em] text-muted">{humanize((slide.type || slide.slide_type))}</div>
              {editMode ? (
                <input
                  aria-label={`Slide ${i + 1} title`}
                  className="mt-4 w-full bg-transparent text-3xl font-semibold leading-tight outline-none focus-visible:ring-2 focus-visible:ring-accent/40 focus-visible:bg-stonepanel/30 rounded px-1 -mx-1"
                  value={slide.title}
                  onChange={e => updateSlide(i, "title", e.target.value)}
                />
              ) : (
                <h2 className="mt-4 text-3xl font-semibold leading-tight">{slide.title}</h2>
              )}
              {slide.subtitle && (editMode ? (
                <input aria-label={`Slide ${i + 1} subtitle`} className="mt-2 w-full bg-transparent text-lg text-muted outline-none focus-visible:ring-2 focus-visible:ring-accent/40 focus-visible:bg-stonepanel/30 rounded px-1 -mx-1" value={slide.subtitle} onChange={e => updateSlide(i, "subtitle", e.target.value)} />
              ) : (
                <p className="mt-2 text-lg text-muted">{slide.subtitle}</p>
              ))}
              {slide.bullets && slide.bullets.length > 0 && (
                <ul className="mt-6 space-y-2">
                  {slide.bullets.map((b, j) => (
                    <li key={j} className="flex items-start gap-2 text-base leading-6 text-ink/80">
                      <span>—</span>
                      {editMode ? (
                        <div className="flex flex-1 items-start gap-1">
                          <input aria-label={`Slide ${i + 1} bullet ${j + 1}`} className="flex-1 bg-transparent outline-none focus-visible:ring-2 focus-visible:ring-accent/40 focus-visible:bg-stonepanel/30 rounded px-1 -mx-1" value={b} onChange={e => updateBullet(i, j, e.target.value)} />
                          <button type="button" aria-label={`Remove slide ${i + 1} bullet ${j + 1}`} className="flex min-h-8 min-w-8 items-center justify-center text-xs text-red-500 hover:text-red-700" onClick={() => removeBullet(i, j)}><span aria-hidden="true">✕</span></button>
                        </div>
                      ) : (
                        <span>{b}</span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              {editMode && (
                <button className="mt-2 text-xs text-accent hover:underline" onClick={() => addBullet(i)}>+ Add bullet</button>
              )}
              {slide.body && (editMode ? (
                <textarea aria-label={`Slide ${i + 1} body`} className="mt-4 w-full bg-transparent text-base leading-6 text-ink/80 outline-none focus-visible:ring-2 focus-visible:ring-accent/40 focus-visible:bg-stonepanel/30 rounded px-1 -mx-1 resize-none" rows={3} value={slide.body} onChange={e => updateSlide(i, "body", e.target.value)} />
              ) : (
                <p className="mt-4 text-base leading-6 text-ink/80">{slide.body}</p>
              ))}
            </div>
          ))}
          {(!deck?.slides || deck.slides.length === 0) && (
            <div className="flex aspect-video flex-col items-center justify-center rounded-2xl bg-paper p-6 text-center sm:p-12">
              <p className="text-muted">No deck slides yet. Save outputs and export deck JSON to preview.</p>
            </div>
          )}
        </div>
      </div>
    </dialog>
  );
}
