"use client";
import { useEffect, useRef, useState } from "react";
import { Check, X } from "lucide-react";

export function SignatureModal({ action, onSubmit, onClose, returnFocusTo }: {
  action: "approve" | "reject";
  returnFocusTo?: HTMLElement;
  onSubmit: (name: string, comment: string) => Promise<void>;
  onClose: () => void;
}) {
  const [name, setName] = useState("");
  const [comment, setComment] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const isApproval = action === "approve";
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const scroll = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const element = dialog.current;
    element?.showModal();
    element?.querySelector<HTMLInputElement>("#signer-name")?.focus();
    return () => {
      element?.close(); document.body.style.overflow = scroll;
      const trigger = returnFocusTo?.isConnected ? returnFocusTo : previous;
      const target = trigger?.matches(":disabled") ? trigger.closest("article")?.querySelector<HTMLElement>("button[aria-controls]") : trigger;
      target?.focus();
    };
  }, []);
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (pending.current || !name.trim() || !agreed || (!isApproval && !comment.trim())) return;
    pending.current = true;
    setSaving(true); setError("");
    try { await onSubmit(name.trim(), comment.trim()); }
    catch (err) { setError(err instanceof Error ? err.message : "Could not record your decision. Please try again."); }
    finally { pending.current = false; setSaving(false); }
  }
  return <dialog ref={dialog} aria-labelledby="signature-title" aria-describedby="signature-description" onCancel={event => { event.preventDefault(); if (!pending.current) onClose(); }} className="m-auto max-h-[calc(100dvh-32px)] w-[calc(100%-32px)] max-w-lg overflow-y-auto rounded-lg border border-line bg-white p-0 text-ink shadow-xl backdrop:bg-ink/50">
    <form onSubmit={submit} className="p-6 sm:p-8" aria-busy={saving}>
      <div className="mb-5 flex items-center justify-between"><span className="label">Record your decision</span><button type="button" aria-label="Close decision" disabled={saving} onClick={onClose} className="flex h-11 w-11 items-center justify-center rounded-md text-muted hover:bg-paper"><X size={18} /></button></div>
      <h2 id="signature-title" className="display-title text-4xl">{isApproval ? "Ready to move forward." : "Let’s refine the direction."}</h2>
      <p id="signature-description" className="mt-4 text-sm leading-6 text-muted">{isApproval ? "Your approval and typed signature will be shared with the studio." : "Tell the studio what needs attention. Your request and typed signature will be recorded."}</p>
      <fieldset disabled={saving} className="mt-6 space-y-5">
        <div><label htmlFor="signer-name" className="label">Full name</label><input autoFocus id="signer-name" name="name" autoComplete="name" required maxLength={255} className="input mt-2" value={name} onChange={e => setName(e.target.value)} /></div>
        <div><label htmlFor="signature-comment" className="label">{isApproval ? "A note to the studio (optional)" : "What needs to change?"}</label><textarea id="signature-comment" required={!isApproval} rows={3} className="input mt-2" value={comment} onChange={e => setComment(e.target.value)} /></div>
        <label className="flex cursor-pointer items-start gap-3 text-sm leading-6"><input className="mt-1 h-4 w-4 shrink-0 accent-accent" type="checkbox" required checked={agreed} onChange={e => setAgreed(e.target.checked)} />I confirm this is my decision and typed signature.</label>
      </fieldset>
      {error && <p role="alert" className="mt-4 rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      <div className="mt-7 flex flex-wrap justify-end gap-3"><button className="studio-button-secondary" type="button" disabled={saving} onClick={onClose}>Cancel</button><button className="studio-button" type="submit" disabled={saving || !name.trim() || !agreed || (!isApproval && !comment.trim())}><Check size={16} aria-hidden="true" />{saving ? "Recording…" : isApproval ? "Confirm approval" : "Request changes"}</button></div>
    </form>
  </dialog>;
}
