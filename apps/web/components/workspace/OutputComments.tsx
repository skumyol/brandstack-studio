"use client";
import { useEffect, useState } from "react";
import { api, OutputComment } from "@/lib/api";

/** Internal studio discussion on one output. Never shown in client review. */
export function OutputComments({ projectId, outputId }: { projectId: number; outputId: number }) {
  const [comments, setComments] = useState<OutputComment[] | null>(null);
  const [body, setBody] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const base = `/projects/${projectId}/outputs/${outputId}/comments`;

  useEffect(() => {
    let cancelled = false;
    api<OutputComment[]>(base).then(c => { if (!cancelled) setComments(c); })
      .catch(err => { if (!cancelled) { setComments([]); setError(err instanceof Error ? err.message : "Could not load comments."); } });
    return () => { cancelled = true; };
  }, [base]);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (!body.trim() || saving) return;
    setSaving(true); setError("");
    try {
      const created = await api<OutputComment>(base, { method: "POST", body: JSON.stringify({ body: body.trim() }) });
      setComments(prev => [...(prev || []), created]);
      setBody("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not post the comment.");
    } finally { setSaving(false); }
  }

  async function remove(id: number) {
    setError("");
    try {
      await api(`${base}/${id}`, { method: "DELETE" });
      setComments(prev => (prev || []).filter(c => c.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete the comment.");
    }
  }

  return (
    <div className="mt-2 space-y-1.5 border-t border-line pt-1.5" aria-label="Studio comments">
      <p className="text-[11px] text-muted">Studio only. Clients never see these comments.</p>
      {comments === null && <p className="text-xs text-muted">Loading comments…</p>}
      {comments?.length === 0 && <p className="text-xs text-muted">No comments yet.</p>}
      {comments?.map(c => (
        <div key={c.id} className="group rounded bg-stonepanel/50 p-1.5">
          <div className="flex items-center justify-between gap-2 text-[11px] text-muted">
            <span><span className="font-medium text-ink">{c.author}</span> · {new Date(c.created_at).toLocaleDateString(undefined, { day: "numeric", month: "short" })}</span>
            <button className="text-muted hover:text-red-700" aria-label={`Delete comment by ${c.author}`} onClick={() => void remove(c.id)}>Delete</button>
          </div>
          <p className="mt-0.5 whitespace-pre-wrap text-xs leading-4">{c.body}</p>
        </div>
      ))}
      {error && <p role="alert" className="text-xs text-red-700">{error}</p>}
      <form onSubmit={add} className="flex gap-1.5">
        <input aria-label="Add a studio comment" className="input min-w-0 flex-1 px-2 py-1 text-xs" placeholder="Add a comment for the team…" maxLength={4000} value={body} onChange={e => setBody(e.target.value)} disabled={saving} />
        <button className="rounded-md bg-ink px-2.5 text-xs text-paper disabled:opacity-50" disabled={saving || !body.trim()} type="submit">{saving ? "…" : "Post"}</button>
      </form>
    </div>
  );
}
