"use client";
import React from "react";
import { MessageAttachment, MessageAttachments } from "@/components/ai-elements/message";
import { FileText, ImageIcon, X } from "lucide-react";
import { UploadedFile, formatFileSize } from "@/lib/upload";

export function UploadPreview({ uploads, onRemove, disabled = false }: { uploads: UploadedFile[]; onRemove: (idx: number) => void; disabled?: boolean }) {
  if (uploads.length === 0) return null;

  return (
    <div className="border-b border-line px-3 py-2" aria-label="Attachments">
      <p className="mb-2 text-xs text-muted">Ready to send · {formatFileSize(uploads.reduce((sum, file) => sum + file.size, 0))}</p>
      <MessageAttachments>{uploads.map((file, idx) => <MessageAttachment key={idx} data={{type:"file",url:file.preview || "",mediaType:file.mime_type,filename:file.name}} onRemove={disabled ? undefined : () => onRemove(idx)} className="h-20 w-24 shrink-0"/>)}</MessageAttachments>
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
