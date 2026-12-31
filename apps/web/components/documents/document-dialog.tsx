"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { SimpleSelect } from "@/components/common/simple-select";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/lib/api";
import { formatBytes, formatDateTime, titleCase } from "@/lib/format";
import type { DocumentItem } from "@/lib/types";
import { documentsService } from "@/services/documents";

export function DocumentDialog({
  doc,
  categories,
  canEdit,
  onOpenChange,
}: {
  doc: DocumentItem | null;
  categories: string[];
  canEdit: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Dialog open={!!doc} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        {doc && (
          <DocumentForm
            key={`${doc.id}:${doc.updated_at}`}
            doc={doc}
            categories={categories}
            canEdit={canEdit}
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}

function DocumentForm({
  doc,
  categories,
  canEdit,
  onClose,
}: {
  doc: DocumentItem;
  categories: string[];
  canEdit: boolean;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState(doc.title ?? "");
  const [description, setDescription] = useState(doc.description ?? "");
  const [category, setCategory] = useState(doc.category ?? "");
  const [tags, setTags] = useState(doc.tags.join(", "));

  const save = useMutation({
    mutationFn: () =>
      documentsService.update(doc.id, {
        title: title.trim() || null,
        description: description.trim() || null,
        category: category || null,
        tags: tags.split(",").map((t) => t.trim()).filter(Boolean),
      }),
    onSuccess: () => {
      toast.success("Document updated");
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      onClose();
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  return (
    <>
        <DialogHeader>
          <DialogTitle className="truncate pr-6">{doc.original_filename}</DialogTitle>
          <DialogDescription>
            {`${doc.file_extension.toUpperCase()} · ${formatBytes(doc.file_size)} · uploaded ${formatDateTime(doc.created_at)}${doc.uploaded_by ? ` by ${doc.uploaded_by.full_name}` : ""}`}
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-4">
          <div className="grid gap-1.5">
            <Label htmlFor="doc-title">Title</Label>
            <Input id="doc-title" value={title} onChange={(e) => setTitle(e.target.value)} disabled={!canEdit} />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="doc-desc">Description</Label>
            <Textarea id="doc-desc" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} disabled={!canEdit} />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="grid gap-1.5">
              <Label>Category</Label>
              <SimpleSelect
                value={category}
                onChange={setCategory}
                allLabel="Uncategorised"
                disabled={!canEdit}
                options={categories.map((c) => ({ value: c, label: titleCase(c) }))}
              />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="doc-tags">Tags</Label>
              <Input id="doc-tags" value={tags} onChange={(e) => setTags(e.target.value)} disabled={!canEdit} />
            </div>
          </div>
          {doc.checksum_sha256 && (
            <p className="truncate font-mono text-[11px] text-muted-foreground" title={doc.checksum_sha256}>
              SHA-256 {doc.checksum_sha256}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Close</Button>
          {canEdit && (
            <Button onClick={() => save.mutate()} disabled={save.isPending}>
              {save.isPending && <Loader2 className="animate-spin" />} Save
            </Button>
          )}
        </DialogFooter>
    </>
  );
}
