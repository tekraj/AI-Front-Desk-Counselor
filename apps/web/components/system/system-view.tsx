"use client";

import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";

import { PageHeader } from "@/components/common/page-header";
import { StatusBadge } from "@/components/common/status-badge";
import { useRealtime } from "@/components/providers/realtime-provider";
import { useSoftphone } from "@/components/providers/softphone-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatDateTime, titleCase } from "@/lib/format";
import { dashboardService } from "@/services/misc";

export function SystemView() {
  const report = useQuery({
    queryKey: ["dashboard", "services"],
    queryFn: () => dashboardService.services(),
    refetchInterval: 15_000,
  });
  const realtime = useRealtime();
  const softphone = useSoftphone();
  const r = report.data;

  return (
    <div className="space-y-6">
      <PageHeader
        title="System Status"
        description="Health of the platform services as seen by the API gateway."
        actions={
          <Button variant="outline" onClick={() => report.refetch()} disabled={report.isFetching}>
            <RefreshCw className={report.isFetching ? "animate-spin" : undefined} /> Refresh
          </Button>
        }
      />
      <div className="grid gap-4 md:grid-cols-3">
        <Card size="sm">
          <CardHeader>
            <CardDescription>Overall</CardDescription>
            <CardTitle>{r ? <StatusBadge status={r.status} label={titleCase(r.status)} /> : <Skeleton className="h-6 w-20" />}</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            {r && `API v${r.version} · ${r.environment}`}
            {report.dataUpdatedAt > 0 && ` · checked ${formatDateTime(new Date(report.dataUpdatedAt).toISOString())}`}
          </CardContent>
        </Card>
        <Card size="sm">
          <CardHeader>
            <CardDescription>Your real-time connection</CardDescription>
            <CardTitle><StatusBadge status={realtime.state === "connected" ? "online" : realtime.state} label={titleCase(realtime.state)} /></CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">Centrifugo WebSocket for live events.</CardContent>
        </Card>
        <Card size="sm">
          <CardHeader>
            <CardDescription>Your softphone</CardDescription>
            <CardTitle><StatusBadge status={softphone.registration === "registered" ? "online" : softphone.registration} label={titleCase(softphone.registration)} /></CardTitle>
          </CardHeader>
          <CardContent className="truncate text-xs text-muted-foreground">
            {softphone.credentials ? `ext ${softphone.credentials.extension} via ${softphone.credentials.ws_url}` : softphone.error ?? "SIP over WebSocket to Asterisk."}
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Services</CardTitle>
        </CardHeader>
        <CardContent>
          {!r ? (
            <Skeleton className="h-48" />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Service</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Latency</TableHead>
                  <TableHead>Detail</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {r.services.map((s) => (
                  <TableRow key={s.name}>
                    <TableCell className="font-medium">{titleCase(s.name)}</TableCell>
                    <TableCell><StatusBadge status={s.status} /></TableCell>
                    <TableCell className="text-right font-mono text-sm">{s.latency_ms != null ? `${s.latency_ms.toFixed(0)} ms` : "-"}</TableCell>
                    <TableCell className="max-w-md truncate text-sm text-muted-foreground" title={s.detail ?? undefined}>{s.detail ?? ""}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
