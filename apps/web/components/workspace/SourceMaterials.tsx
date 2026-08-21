"use client";
import { useEffect, useRef, useState } from "react";
import { api, SourceMaterialOut, uploadSourceMaterial, deleteSourceMaterial } from "@/lib/api";
import { Upload, FileText, ImageIcon, Trash2, Download } from "lucide-react";
import { formatFileSize } from "@/lib/upload";

const ACCEPT = ".pdf,.txt,text/plain,image/png,image/jpeg,image/webp,image/gif";

export function SourceMaterials({ projectId }: { projectId: number }) {
  const [materials, setMaterials] = useState<SourceMaterialOut[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [showList, setShowList] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "/api";

  useEffect(() => {
    load();
  }, [projectId]);

  async function load() {
    try {
      const data = await api<SourceMaterialOut[]>(`/projects/${projectId}/source-materials`);
      setMaterials(data);
    } catch {
      setMaterials([]);
    }
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    setUploading(true);
    setError("");
    try {
      for (const file of Array.from(files)) {
        await uploadSourceMaterial(projectId, file);
      }
      await load();
    } catch (err: any) {
      setError(err.message || "Upload failed");
    }
    setUploading(false);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  async function handleDelete(id: number) {
    try {
      await deleteSourceMaterial(id);
      await load();
    } catch (err: any) {
      setError(err.message || "Delete failed");
    }
  }

  const totalSize = materials.reduce((s, m) => s + m.file_size, 0);

  return (
    <div className="border-t border-line bg-paper">
      <div className="flex items-center gap-2 px-3 py-1.5">
        <input
          ref={fileInputRef}
          type="file"
          accept={ACCEPT}
          multiple
          onChange={handleUpload}
          className="hidden"
        />
        <button
          className="flex items-center gap-1 text-[11px] text-muted hover:text-ink"
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading}
        >
          <Upload className="h-3.5 w-3.5" />
          {uploading ? "Uploading..." : "Upload Source"}
        </button>
        {materials.length > 0 && (
          <button
            className="ml-auto text-[10px] text-muted hover:text-ink"
            onClick={() => setShowList(!showList)}
          >
            {showList ? "Hide" : `${materials.length} file${materials.length > 1 ? "s" : ""}`}
            {" "}
            ({formatFileSize(totalSize)})
          </button>
        )}
      </div>
      {error && (
        <div className="px-3 pb-1.5 text-[10px] text-red-600">{error}</div>
      )}
      {showList && materials.length > 0 && (
        <div className="max-h-48 overflow-y-auto px-3 pb-2">
          {materials.map((m) => (
            <div
              key={m.id}
              className="flex items-center gap-2 border-b border-line/50 py-1.5 last:border-0"
            >
              {m.source_type === "image" ? (
                <ImageIcon className="h-3.5 w-3.5 shrink-0 text-muted" />
              ) : (
                <FileText className="h-3.5 w-3.5 shrink-0 text-muted" />
              )}
              <div className="min-w-0 flex-1">
                <div className="truncate text-[11px] font-medium">{m.title}</div>
                <div className="text-[9px] text-muted">
                  {m.source_type} · {formatFileSize(m.file_size)}
                </div>
              </div>
              {m.file_path && (
                <a
                  href={`${API_BASE}/source-materials/${m.id}/download`}
                  className="text-muted hover:text-ink"
                  title="Download"
                >
                  <Download className="h-3 w-3" />
                </a>
              )}
              <button
                className="text-muted hover:text-red-600"
                onClick={() => handleDelete(m.id)}
                title="Delete"
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
