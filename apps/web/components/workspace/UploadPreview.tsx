"use client";
import React from "react";
import { FileText, ImageIcon, X } from "lucide-react";
import { UploadedFile, formatFileSize } from "@/lib/upload";

export function UploadPreview({ uploads, onRemove, disabled = false }: { uploads: UploadedFile[]; onRemove: (idx: number) => void; disabled?: boolean }) {
  if (uploads.length === 0) return null;

  return (
    <div className="studio-card p-3">
      <div className="mb-2 flex items-center gap-2">
        <span className="text-xs font-medium">Ready to send ({uploads.length})</span>
        <span className="text-xs text-muted">{formatFileSize(uploads.reduce((s, u) => s + u.size, 0))}</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {uploads.map((u, idx) => (
          <div key={idx} className="relative">
            {u.preview ? (
              <img src={u.preview} alt={u.name} className="h-16 w-16 rounded-lg object-cover border border-line" />
            ) : (
              <div className="flex h-16 w-16 flex-col items-center justify-center gap-1 rounded-lg border border-line bg-stonepanel">
                {u.mime_type === "application/pdf" ? (
                  <FileText className="h-5 w-5 text-accent" />
                ) : (
                  <ImageIcon className="h-5 w-5 text-muted" />
                )}
                <span className="text-xs uppercase text-muted">{u.mime_type.split("/")[1] || "file"}</span>
              </div>
            )}
            <button
              className="absolute -top-1 -right-1 flex min-h-11 min-w-11 items-center justify-center rounded-full bg-ink text-paper"
              aria-label={`Remove ${u.name}`} disabled={disabled}
              onClick={() => onRemove(idx)}
            >
              <X className="h-2.5 w-2.5" />
            </button>
            <div className="mt-0.5 w-24 truncate text-xs text-muted" title={u.name}>{u.name}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function DropZoneOverlay({ visible }: { visible: boolean }) {
  if (!visible) return null;
  return (
    <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center rounded-xl border-2 border-dashed border-accent bg-accent/5">
      <div className="flex flex-col items-center gap-2 text-accent">
        <ImageIcon className="h-8 w-8" />
        <span className="text-xs font-medium">Drop files to upload</span>
      </div>
    </div>
  );
}
