"use client";
import { Check, MessageSquare, PencilLine } from "lucide-react";
export function FeedbackActions({ onAction, approved = false, disabled = false }: { onAction: (action: "approve" | "reject" | "comment", trigger: HTMLButtonElement) => void; approved?: boolean; disabled?: boolean }) {
  return <div className="flex flex-wrap gap-3">
    <button disabled={disabled || approved} className="studio-button" onClick={event => onAction("approve", event.currentTarget)}><Check size={16} aria-hidden="true" />{approved ? "Approved" : "Approve"}</button>
    <button disabled={disabled} className="studio-button-secondary" onClick={event => onAction("reject", event.currentTarget)}><PencilLine size={16} aria-hidden="true" />Request changes</button>
    <button disabled={disabled} className="studio-button-secondary" onClick={event => onAction("comment", event.currentTarget)}><MessageSquare size={16} aria-hidden="true" />Comment</button>
  </div>;
}
