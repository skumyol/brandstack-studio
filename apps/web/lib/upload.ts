export const IMAGE_MIME_TYPES = ["image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif"];
export const FILE_MIME_TYPES = ["application/pdf", "image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif", "text/plain"];
export const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10MB

export interface UploadedFile {
  name: string;
  type: "image" | "file";
  mime_type: string;
  data: string;
  preview?: string;
  size: number;
}

export function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result as string;
      const base64 = result.split(",")[1] || "";
      resolve(base64);
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

export function validateFile(file: File): string | null {
  if (file.size > MAX_FILE_SIZE) {
    const sizeMB = (file.size / 1024 / 1024).toFixed(1);
    return `File too large (${sizeMB} MB). The limit is 10 MB.`;
  }
  if (!FILE_MIME_TYPES.includes(file.type)) {
    return `Unsupported type: ${file.type || "unknown"}. Supported: PDF, PNG, JPEG, WebP, GIF, text.`;
  }
  return null;
}

export async function processFile(file: File): Promise<UploadedFile> {
  const base64 = await fileToBase64(file);
  const isImage = IMAGE_MIME_TYPES.includes(file.type);
  return {
    name: file.name,
    type: isImage ? "image" : "file",
    mime_type: file.type,
    data: base64,
    preview: isImage ? `data:${file.type};base64,${base64}` : undefined,
    size: file.size,
  };
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)}KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)}MB`;
}
