"use client";

import { useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileUp, Loader2, UploadCloud, X, XCircle } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { SimpleSelect } from "@/components/common/simple-select";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { errorMessage } from "@/lib/api";
import { formatBytes, titleCase } from "@/lib/format";
import type { UploadConfig } from "@/lib/types";
import { cn } from "@/lib/utils";
import { documentsService } from "@/services/documents";

interface QueueItem {
  key: string;
  file: File;
  progress: number;
  state: "queued" | "uploading" | "done" | "error";
  error?: string;
  controller?: AbortController;
}

/** Client-side checks mirror the server's; the server remains authoritative. */
function validate(file: File, config: UploadConfig): string | null {
  const ext = file.name.includes(".") ? file.name.split(".").pop()!.toLowerCase() : "";
  if (!config.allowed_extensions.includes(ext)) return `.${ext || "?"} files are not allowed`;
  if (file.size === 0) return "File is empty";
  if (file.size > config.max_upload_size_bytes) return `Larger than ${formatBytes(config.max_upload_size_bytes)}`;
  return null;
}

export function UploadPanel({ config }: { config: UploadConfig }) {
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [category, setCategory] = useState("");
  const [tags, setTags] = useState("");

  const patch = (key: string, update: Partial<QueueItem>) =>
    setQueue((q) => q.map((item) => (item.key === key ? { ...item, ...update } : item)));

  async function uploadOne(item: QueueItem) {
    const controller = new AbortController();
    patch(item.key, { state: "uploading", controller, progress: 0 });
    try {
      await documentsService.upload(
        item.file,
        { category: category || undefined, tags: tags || undefined },
        (fraction) => patch(item.key, { progress: Math.round(fraction * 100) }),
        controller.signal,
      );
      patch(item.key, { state: "done", progress: 100 });
    } catch (err) {
      patch(item.key, { state: "error", error: errorMessage(err) });
    }
  }

  async function addFiles(files: FileList | File[]) {
    const items: QueueItem[] = Array.from(files).map((file) => {
      const error = validate(file, config);
      return { key: crypto.randomUUID(), file, progress: 0, state: error ? "error" : "queued", error: error ?? undefined };
    });
    setQueue((q) => [...items, ...q]);
    const valid = items.filter((i) => i.state === "queued");
    // Upload sequentially to keep server load and progress readable.
    for (const item of valid) await uploadOne(item);
    if (valid.length) {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      const failed = items.length - valid.length;
      if (failed) toast.warning(`${failed} file(s) rejected before upload`);
    }
  }

  const accept = config.allowed_extensions.map((e) => `.${e}`).join(",");
  return (
    <Card>
      <CardHeader>
        <CardTitle>Upload documents</CardTitle>
        <CardDescription>
          {config.allowed_extensions.map((e) => e.toUpperCase()).join(", ")} · up to {formatBytes(config.max_upload_size_bytes)} each.
          Files are stored for the AI agents&apos; knowledge base (indexing comes in a later phase).
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="grid gap-1.5">
            <Label>Category (applies to new uploads)</Label>
            <SimpleSelect
              value={category}
              onChange={setCategory}
              allLabel="Uncategorised"
              options={config.categories.map((c) => ({ value: c, label: titleCase(c) }))}
            />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="upload-tags">Tags (comma separated)</Label>
            <Input id="upload-tags" placeholder="fees, 2027, bsc-csit" value={tags} onChange={(e) => setTags(e.target.value)} />
          </div>
        </div>
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            if (e.dataTransfer.files.length) addFiles(e.dataTransfer.files);
          }}
          className={cn(
            "flex w-full flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed p-8 text-sm transition-colors",
            dragging ? "border-primary bg-primary/5" : "border-border hover:bg-muted/50",
          )}
        >
          <UploadCloud className="size-8 text-muted-foreground" />
          <span className="font-medium">Drop files here or click to browse</span>
          <span className="text-xs text-muted-foreground">Multiple files supported</span>
        </button>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={accept}
          className="hidden"
          onChange={(e) => {
            if (e.target.files?.length) addFiles(e.target.files);
            e.target.value = "";
          }}
        />
        {queue.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <p className="text-sm font-medium">Upload queue</p>
              <Button variant="ghost" size="sm" onClick={() => setQueue((q) => q.filter((i) => i.state === "uploading" || i.state === "queued"))}>
                Clear finished
              </Button>
            </div>
            {queue.map((item) => (
              <div key={item.key} className="flex items-center gap-3 rounded-md border p-2.5">
                {item.state === "done" ? (
                  <CheckCircle2 className="size-4 shrink-0 text-emerald-600" />
                ) : item.state === "error" ? (
                  <XCircle className="size-4 shrink-0 text-destructive" />
                ) : item.state === "uploading" ? (
                  <Loader2 className="size-4 shrink-0 animate-spin text-primary" />
                ) : (
                  <FileUp className="size-4 shrink-0 text-muted-foreground" />
                )}
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex justify-between gap-2 text-sm">
                    <span className="truncate">{item.file.name}</span>
                    <span className="shrink-0 text-xs text-muted-foreground">{formatBytes(item.file.size)}</span>
                  </div>
                  {item.state === "error" ? (
                    <p className="text-xs text-destructive">{item.error}</p>
                  ) : (
                    <Progress value={item.progress} className="h-1.5" />
                  )}
                </div>
                {item.state === "uploading" && (
                  <Button variant="ghost" size="icon-sm" aria-label="Cancel upload" onClick={() => item.controller?.abort()}>
                    <X />
                  </Button>
                )}
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
