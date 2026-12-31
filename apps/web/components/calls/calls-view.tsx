"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Clock, History, PhoneIncoming, PhoneMissed, PhoneOutgoing, Search } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { EmptyState } from "@/components/common/empty-state";
import { PageHeader } from "@/components/common/page-header";
import { Pagination } from "@/components/common/pagination";
import { SimpleSelect } from "@/components/common/simple-select";
import { StatCard } from "@/components/common/stat-card";
import { StatusBadge } from "@/components/common/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { callNumber, callParty } from "@/lib/calls";
import { formatDuration, formatSmart, titleCase } from "@/lib/format";
import type { CallDirection, CallStatus, HandledBy } from "@/lib/types";
import { type CallFilters, callsService } from "@/services/calls";

import { CallDetailSheet } from "./call-detail-sheet";

const STATUSES: CallStatus[] = ["in_progress", "ringing", "completed", "missed", "rejected", "busy", "no_answer", "failed", "cancelled"];

export function CallsView() {
  const [search, setSearch] = useState("");
  const [direction, setDirection] = useState("");
  const [status, setStatus] = useState("");
  const [handledBy, setHandledBy] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const deferred = useDeferredValue(search);

  const stats = useQuery({ queryKey: ["calls", "stats"], queryFn: () => callsService.stats() });
  const filters: CallFilters = {
    search: deferred || undefined,
    direction: direction as CallDirection | "",
    status: status as CallStatus | "",
    handled_by: handledBy as HandledBy | "",
    page,
    page_size: 25,
  };
  const list = useQuery({
    queryKey: ["calls", "list", filters],
    queryFn: () => callsService.list(filters),
    placeholderData: keepPreviousData,
  });
  const on = <T,>(fn: (v: T) => void) => (v: T) => {
    fn(v);
    setPage(1);
  };

  return (
    <div className="space-y-6">
      <PageHeader title="Call History" description="Every inbound, outbound and AI-handled call." />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Inbound today" icon={PhoneIncoming} value={stats.data?.today_inbound ?? 0} loading={stats.isPending} />
        <StatCard label="Outbound today" icon={PhoneOutgoing} value={stats.data?.today_outbound ?? 0} loading={stats.isPending} />
        <StatCard label="Missed today" icon={PhoneMissed} value={stats.data?.today_missed ?? 0} loading={stats.isPending} accent="text-red-600" />
        <StatCard label="Avg. duration (30d)" icon={Clock} value={formatDuration(stats.data?.avg_duration_seconds)} loading={stats.isPending} />
      </div>
      <Card>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <div className="relative min-w-60 flex-1">
              <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input className="pl-8" placeholder="Search number or name…" value={search} onChange={(e) => on(setSearch)(e.target.value)} />
            </div>
            <SimpleSelect value={direction} onChange={on(setDirection)} allLabel="All directions" options={["inbound", "outbound", "internal"].map((v) => ({ value: v, label: titleCase(v) }))} />
            <SimpleSelect value={status} onChange={on(setStatus)} allLabel="All statuses" options={STATUSES.map((v) => ({ value: v, label: titleCase(v) }))} />
            <SimpleSelect value={handledBy} onChange={on(setHandledBy)} allLabel="Human & AI" options={[{ value: "human", label: "Human" }, { value: "ai", label: "AI agent" }]} />
          </div>
          {list.isPending ? (
            <Skeleton className="h-72" />
          ) : !list.data?.items.length ? (
            <EmptyState icon={History} title="No calls found" description="Calls appear here as soon as they start." />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Party</TableHead>
                  <TableHead>Direction</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Handled by</TableHead>
                  <TableHead className="text-right">Duration</TableHead>
                  <TableHead className="text-right">Started</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.items.map((c) => (
                  <TableRow key={c.id} className="cursor-pointer" onClick={() => setSelected(c.id)}>
                    <TableCell>
                      <div className="font-medium">{callParty(c)}</div>
                      <div className="font-mono text-xs text-muted-foreground">{callNumber(c)}</div>
                    </TableCell>
                    <TableCell>{titleCase(c.direction)}</TableCell>
                    <TableCell><StatusBadge status={c.status} /></TableCell>
                    <TableCell className="text-sm">
                      {c.handled_by === "ai" ? <StatusBadge status="ai" label="AI agent" /> : c.answered_by?.full_name ?? c.initiated_by?.full_name ?? "-"}
                    </TableCell>
                    <TableCell className="text-right font-mono text-sm">{formatDuration(c.duration_seconds)}</TableCell>
                    <TableCell className="text-right text-sm text-muted-foreground">{formatSmart(c.started_at)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
          {list.data && <Pagination page={list.data.page} pages={list.data.pages} total={list.data.total} onChange={setPage} />}
        </CardContent>
      </Card>
      <CallDetailSheet callId={selected} onOpenChange={(o) => !o && setSelected(null)} />
    </div>
  );
}
