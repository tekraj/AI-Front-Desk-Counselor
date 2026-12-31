import { api, apiFetch, uploadWithProgress } from "@/lib/api";
import type { DocumentItem, DocumentStats, DocumentStatus, Page, UploadConfig } from "@/lib/types";

export interface DocumentFilters {
  search?: string;
  status?: DocumentStatus | "";
  category?: string;
  extension?: string;
  sort?: "created_at" | "original_filename" | "file_size";
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface UploadMeta {
  title?: string;
  description?: string;
  category?: string;
  tags?: string;
}

export const documentsService = {
  list: (f: DocumentFilters) => api.get<Page<DocumentItem>>("/documents", { ...f }),
  config: () => api.get<UploadConfig>("/documents/config"),
  stats: () => api.get<DocumentStats>("/documents/stats"),
  get: (id: string) => api.get<DocumentItem>(`/documents/${id}`),
  update: (id: string, data: Partial<Pick<DocumentItem, "title" | "description" | "category" | "tags">>) =>
    api.patch<DocumentItem>(`/documents/${id}`, data),
  remove: (id: string) => api.delete<{ message: string }>(`/documents/${id}`),
  upload(file: File, meta: UploadMeta, onProgress: (f: number) => void, signal?: AbortSignal) {
    const form = new FormData();
    form.append("file", file);
    Object.entries(meta).forEach(([k, v]) => v && form.append(k, v));
    return uploadWithProgress<DocumentItem>("/documents", form, onProgress, signal);
  },
  async download(doc: DocumentItem) {
    const res = await apiFetch<Response>(`/documents/${doc.id}/download`, { raw: true });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = Object.assign(document.createElement("a"), { href: url, download: doc.original_filename });
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};
