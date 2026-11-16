"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { SourceStatus, getSourceStatus, reprocessSource, uploadSourceMaterial } from "@/lib/api";
import { Button } from "@/components/ui/button";

type Item = { key: number; name: string; sourceId?: number; error?: string; status?: SourceStatus };
const ACCEPT = ["application/pdf", "text/plain", "image/png", "image/jpeg", "image/webp", "image/gif"];

export function describeStatus(item: Item): string {
  if (item.error) return `Could not upload: ${item.error}`;
  if (!item.sourceId) return "Uploading…";
  const s = item.status;
  if (!s || s.state === "pending") return "Queued for reading…";
  const done = s.pages.filter(p => p.status === "done").length;
  switch (s.state) {
    case "processing": return `Reading… ${done}/${Math.max(s.pages.length, done) || "?"} pages`;
    case "ready": return s.pages.length > 1 ? `Ready · ${s.pages.length} pages read` : "Ready";
    case "partial": return s.failed_pages.length
      ? `Mostly read · page${s.failed_pages.length === 1 ? "" : "s"} ${s.failed_pages.slice(0, 6).join(", ")}${s.failed_pages.length > 6 ? "…" : ""} failed`
      : `Read ${s.pages_done} of ${s.pages_total} pages · the rest are waiting`;
    case "failed": return "Could not be read";
  }
}

/** Uploads dropped/pasted/picked files as project sources and shows live processing status. */
export function useUploadTray(projectId: number) {
  const [items, setItems] = useState<Item[]>([]);
  const counter = useRef(0);
  const add = useCallback(async (files: File[]) => {
    const ok = files.filter(f => ACCEPT.includes(f.type));
    const rejected = files.filter(f => !ACCEPT.includes(f.type));
    const rows: Item[] = [...ok.map(f => ({ key: ++counter.current, name: f.name || "pasted-image.png" })), ...rejected.map(f => ({ key: ++counter.current, name: f.name, error: "unsupported file type (use PDF, text or an image)" }))];
    setItems(prev => [...prev, ...rows]);
    await Promise.all(ok.map(async (f, i) => {
      const key = rows[i].key;
      try { const src = await uploadSourceMaterial(projectId, f, f.name); setItems(prev => prev.map(r => r.key === key ? { ...r, sourceId: src.id } : r)); }
      catch (e) { setItems(prev => prev.map(r => r.key === key ? { ...r, error: e instanceof Error ? e.message : "upload failed" } : r)); }
    }));
  }, [projectId]);
  useEffect(() => {
    const active = items.filter(i => i.sourceId && (!i.status || i.status.state === "processing" || i.status.state === "pending"));
    if (!active.length) return;
    const id = window.setTimeout(async () => {
      const results = await Promise.all(active.map(async i => { try { return [i.key, await getSourceStatus(projectId, i.sourceId!)] as const; } catch { return null; } }));
      setItems(prev => prev.map(r => { const hit = results.find(x => x && x[0] === r.key); return hit ? { ...r, status: hit[1] } : r; }));
    }, 2000);
    return () => window.clearTimeout(id);
  }, [items, projectId]);
  const retry = useCallback(async (item: Item) => {
    const todo = [...(item.status?.failed_pages || []), ...(item.status?.pending_pages || [])];
    if (!item.sourceId || !todo.length) return;
    await reprocessSource(projectId, item.sourceId, todo);
    setItems(prev => prev.map(r => r.key === item.key ? { ...r, status: r.status ? { ...r.status, state: "processing" } : r.status } : r));
  }, [projectId]);
  const dismiss = useCallback((key: number) => setItems(prev => prev.filter(r => r.key !== key)), []);
  return { items, add, retry, dismiss };
}

export function UploadTray({ items, onRetry, onDismiss }: { items: Item[]; onRetry: (i: Item) => void; onDismiss: (key: number) => void }) {
  if (!items.length) return null;
  return <ul aria-label="Uploaded files" className="flex shrink-0 flex-wrap gap-2 border-t border-line bg-paper px-3 py-2">
    {items.map(i => <li key={i.key} className="flex max-w-full items-center gap-2 rounded-md border border-line px-2 py-1 text-xs" role="status">
      <span className="truncate font-medium" title={i.name}>{i.name}</span><span className={i.error || i.status?.state === "failed" ? "text-red-700" : "text-muted"}>{describeStatus(i)}</span>
      {i.status?.state === "partial" && <Button size="sm" variant="ghost" className="h-6 px-1.5" onClick={() => onRetry(i)}>{i.status.failed_pages.length ? "Retry pages" : "Continue reading"}</Button>}
      <button aria-label={`Dismiss ${i.name}`} className="text-muted hover:text-ink" onClick={() => onDismiss(i.key)}>×</button>
    </li>)}
  </ul>;
}
