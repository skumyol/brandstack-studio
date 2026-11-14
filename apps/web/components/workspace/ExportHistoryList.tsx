"use client";
import { useEffect, useState } from "react";
import { ExportJobOut, listExportJobs } from "@/lib/api";

const TYPE_LABELS: Record<string, string> = {
  markdown: "Markdown", indesign: "InDesign script", "deck-json": "Deck JSON",
  docx: "DOCX", idml: "IDML", pptx: "PPTX", pdf: "PDF",
};

export function ExportHistoryList({ projectId, revision = 0 }: { projectId: number; revision?: number }) {
  const [jobs, setJobs] = useState<ExportJobOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setLoading(true); setError("");
    listExportJobs(projectId)
      .then(loaded => { if (!cancelled) setJobs(loaded); })
      .catch(err => { if (!cancelled) setError(err instanceof Error ? err.message : "Could not load export history."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [projectId, revision, attempt]);

  return (
    <div className="mt-3 border-t border-line pt-3">
      <h4 className="label mb-2">Export history</h4>
      {loading && <p role="status" className="text-xs text-muted">Loading exports…</p>}
      {error && <p role="alert" className="text-xs text-red-700">{error} <button className="underline" onClick={() => setAttempt(v => v + 1)}>Retry</button></p>}
      {!loading && !error && jobs.length === 0 && <p className="text-xs text-muted">No exports yet. Generated files will appear here.</p>}
      {!loading && !error && jobs.map(job => (
        <div key={job.id} className="flex items-center gap-2 rounded bg-stonepanel/50 px-2 py-1 text-xs">
          <span className="font-medium">{TYPE_LABELS[job.export_type] || job.export_type}</span>
          <span className={`rounded-full px-1.5 py-0.5 ${job.status === "completed" ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>{job.status}</span>
          <span className="min-w-0 flex-1 truncate text-muted">{job.file_reference || new Date(job.created_at).toLocaleString()}</span>
          <span className="shrink-0 text-muted">{new Date(job.created_at).toLocaleDateString()}</span>
        </div>
      ))}
    </div>
  );
}
