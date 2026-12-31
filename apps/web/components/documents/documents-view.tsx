"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, BookOpenText, Download, FileText, MoreHorizontal, Pencil, Search, Trash2 } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/confirm-dialog";
import { EmptyState } from "@/components/common/empty-state";
import { PageHeader } from "@/components/common/page-header";
import { Pagination } from "@/components/common/pagination";
import { SimpleSelect } from "@/components/common/simple-select";
import { StatusBadge } from "@/components/common/status-badge";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { errorMessage } from "@/lib/api";
import { formatBytes, formatSmart, titleCase } from "@/lib/format";
import type { DocumentItem, DocumentStatus } from "@/lib/types";
import { type DocumentFilters, documentsService } from "@/services/documents";

import { DocumentDialog } from "./document-dialog";
import { UploadPanel } from "./upload-panel";

type SortKey = NonNullable<DocumentFilters["sort"]>;

function SortIcon({ active, order }: { active: boolean; order: "asc" | "desc" }) {
  if (!active) return null;
  return order === "asc" ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />;
}

export function DocumentsView() {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [extension, setExtension] = useState("");
  const [sort, setSort] = useState<SortKey>("created_at");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<DocumentItem | null>(null);
  const [deleting, setDeleting] = useState<DocumentItem | null>(null);
  const deferredSearch = useDeferredValue(search);

  const config = useQuery({ queryKey: ["documents", "config"], queryFn: () => documentsService.config(), staleTime: Infinity });
  const stats = useQuery({ queryKey: ["documents", "stats"], queryFn: () => documentsService.stats() });
  const filters: DocumentFilters = {
    search: deferredSearch || undefined,
    status: status as DocumentStatus | "",
    category: category || undefined,
    extension: extension || undefined,
    sort,
    order,
    page,
    page_size: 20,
  };
  const list = useQuery({
    queryKey: ["documents", "list", filters],
    queryFn: () => documentsService.list(filters),
    placeholderData: keepPreviousData,
  });

  const remove = useMutation({
    mutationFn: (doc: DocumentItem) => documentsService.remove(doc.id),
    onSuccess: () => {
      toast.success("Document deleted");
      setDeleting(null);
      queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const resetPage = <T,>(fn: (v: T) => void) => (v: T) => {
    fn(v);
    setPage(1);
  };
  const toggleSort = (key: SortKey) => {
    if (sort === key) setOrder((o) => (o === "asc" ? "desc" : "asc"));
    else {
      setSort(key);
      setOrder(key === "original_filename" ? "asc" : "desc");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Documents"
        description={
          stats.data
            ? `${stats.data.total} documents · ${formatBytes(stats.data.total_size_bytes)} stored`
            : "Knowledge base files for admissions and front-desk agents."
        }
      />
      {can("documents:write") && config.data && <UploadPanel config={config.data} />}

      <Card>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <div className="relative min-w-60 flex-1">
              <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                className="pl-8"
                placeholder="Search filename, title, description…"
                value={search}
                onChange={(e) => resetPage(setSearch)(e.target.value)}
              />
            </div>
            <SimpleSelect
              value={category}
              onChange={resetPage(setCategory)}
              allLabel="All categories"
              options={(config.data?.categories ?? []).map((c) => ({ value: c, label: titleCase(c) }))}
            />
            <SimpleSelect
              value={extension}
              onChange={resetPage(setExtension)}
              allLabel="All types"
              options={(config.data?.allowed_extensions ?? []).map((e) => ({ value: e, label: e.toUpperCase() }))}
            />
            <SimpleSelect
              value={status}
              onChange={resetPage(setStatus)}
              allLabel="Any status"
              options={["uploaded", "uploading", "failed"].map((s) => ({ value: s, label: titleCase(s) }))}
            />
          </div>

          {list.isPending ? (
            <Skeleton className="h-64 w-full" />
          ) : !list.data?.items.length ? (
            <EmptyState
              icon={BookOpenText}
              title="No documents"
              description={search || category || extension || status ? "No documents match these filters." : "Upload brochures, fee structures and policies to get started."}
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>
                    <button className="inline-flex items-center gap-1" onClick={() => toggleSort("original_filename")}>
                      Document <SortIcon active={sort === "original_filename"} order={order} />
                    </button>
                  </TableHead>
                  <TableHead>Category</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">
                    <button className="inline-flex items-center gap-1" onClick={() => toggleSort("file_size")}>
                      Size <SortIcon active={sort === "file_size"} order={order} />
                    </button>
                  </TableHead>
                  <TableHead className="text-right">
                    <button className="inline-flex items-center gap-1" onClick={() => toggleSort("created_at")}>
                      Uploaded <SortIcon active={sort === "created_at"} order={order} />
                    </button>
                  </TableHead>
                  <TableHead className="w-10" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.items.map((doc) => (
                  <TableRow key={doc.id} className="cursor-pointer" onClick={() => setSelected(doc)}>
                    <TableCell className="max-w-md">
                      <div className="flex items-center gap-2.5">
                        <div className="flex size-8 shrink-0 items-center justify-center rounded-md bg-muted text-[10px] font-semibold uppercase">
                          {doc.file_extension || <FileText className="size-4" />}
                        </div>
                        <div className="min-w-0">
                          <div className="truncate font-medium">{doc.title || doc.original_filename}</div>
                          <div className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
                            {doc.title && <span className="truncate">{doc.original_filename}</span>}
                            {doc.tags.slice(0, 3).map((t) => (
                              <Badge key={t} variant="secondary" className="h-4 px-1.5 text-[10px]">{t}</Badge>
                            ))}
                          </div>
                        </div>
                      </div>
                    </TableCell>
                    <TableCell>{doc.category ? titleCase(doc.category) : <span className="text-muted-foreground">-</span>}</TableCell>
                    <TableCell><StatusBadge status={doc.status} /></TableCell>
                    <TableCell className="text-right font-mono text-xs">{formatBytes(doc.file_size)}</TableCell>
                    <TableCell className="text-right text-sm text-muted-foreground">{formatSmart(doc.created_at)}</TableCell>
                    <TableCell onClick={(e) => e.stopPropagation()}>
                      <DropdownMenu>
                        <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label="Actions" />}>
                          <MoreHorizontal />
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onClick={() => setSelected(doc)}><Pencil /> Details</DropdownMenuItem>
                          <DropdownMenuItem
                            disabled={doc.status !== "uploaded"}
                            onClick={() => documentsService.download(doc).catch((e) => toast.error(errorMessage(e)))}
                          >
                            <Download /> Download
                          </DropdownMenuItem>
                          {can("documents:delete") && (
                            <>
                              <DropdownMenuSeparator />
                              <DropdownMenuItem variant="destructive" onClick={() => setDeleting(doc)}>
                                <Trash2 /> Delete
                              </DropdownMenuItem>
                            </>
                          )}
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
          {list.data && <Pagination page={list.data.page} pages={list.data.pages} total={list.data.total} onChange={setPage} />}
        </CardContent>
      </Card>

      <DocumentDialog
        doc={selected}
        categories={config.data?.categories ?? []}
        canEdit={can("documents:write")}
        onOpenChange={(o) => !o && setSelected(null)}
      />
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(o) => !o && setDeleting(null)}
        title="Delete document?"
        description={`"${deleting?.original_filename}" will be permanently removed from storage.`}
        confirmLabel="Delete"
        destructive
        pending={remove.isPending}
        onConfirm={() => deleting && remove.mutate(deleting)}
      />
    </div>
  );
}
