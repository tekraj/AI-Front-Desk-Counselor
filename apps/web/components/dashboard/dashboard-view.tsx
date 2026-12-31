"use client";

import { useQuery } from "@tanstack/react-query";
import { BookOpenText, MessagesSquare, PhoneCall, PhoneMissed, Users } from "lucide-react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { PageHeader } from "@/components/common/page-header";
import { StatCard } from "@/components/common/stat-card";
import { StatusBadge } from "@/components/common/status-badge";
import { useAuth } from "@/components/providers/auth-provider";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { callParty } from "@/lib/calls";
import { formatBytes, formatDuration, timeAgo, titleCase } from "@/lib/format";
import { dashboardService } from "@/services/misc";

export function DashboardView() {
  const { user, can } = useAuth();
  const summary = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: () => dashboardService.summary(),
    refetchInterval: 60_000,
  });
  const services = useQuery({
    queryKey: ["dashboard", "services"],
    queryFn: () => dashboardService.services(),
    enabled: can("system:read"),
    refetchInterval: 30_000,
  });
  const s = summary.data;
  const series = (s?.calls_series ?? []).map((p) => ({
    ...p,
    label: new Date(p.date).toLocaleDateString(undefined, { weekday: "short", day: "numeric" }),
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Welcome back, ${user?.full_name.split(" ")[0] ?? ""}`}
        description="Live overview of chats, calls and the knowledge base."
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Active calls"
          icon={PhoneCall}
          loading={summary.isPending}
          value={s?.calls_active ?? 0}
          hint={`${s?.calls_ringing ?? 0} ringing · ${s?.calls_today ?? 0} today`}
        />
        <StatCard
          label="Missed today"
          icon={PhoneMissed}
          loading={summary.isPending}
          value={s?.calls_missed_today ?? 0}
          accent="text-red-600"
        />
        <StatCard
          label="Website chats"
          icon={MessagesSquare}
          loading={summary.isPending}
          value={s?.chats_waiting ?? 0}
          hint={`waiting · ${s?.chats_active ?? 0} active`}
        />
        <StatCard
          label="Documents"
          icon={BookOpenText}
          loading={summary.isPending}
          value={s?.documents_total ?? 0}
          hint={`${formatBytes(s?.documents_size_bytes ?? 0)} · ${s?.documents_recent ?? 0} this week`}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Call volume</CardTitle>
            <CardDescription>Last 7 days by direction</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            {summary.isPending ? (
              <Skeleton className="h-full w-full" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={series} margin={{ left: -20 }}>
                  <CartesianGrid vertical={false} strokeDasharray="3 3" className="stroke-border" />
                  <XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={12} />
                  <YAxis allowDecimals={false} tickLine={false} axisLine={false} fontSize={12} />
                  <Tooltip
                    cursor={{ fill: "var(--muted)" }}
                    contentStyle={{
                      background: "var(--popover)",
                      border: "1px solid var(--border)",
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                  />
                  <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="inbound" name="Inbound" stackId="a" fill="var(--chart-1)" />
                  <Bar dataKey="outbound" name="Outbound" stackId="a" fill="var(--chart-2)" />
                  <Bar dataKey="missed" name="Missed" stackId="a" fill="var(--destructive)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Team</CardTitle>
            <CardDescription>{s?.users_active ?? 0} of {s?.users_total ?? 0} accounts active</CardDescription>
            <CardAction>
              <Users className="size-4 text-muted-foreground" />
            </CardAction>
          </CardHeader>
          <CardContent className="space-y-3">
            {Object.entries(s?.users_by_role ?? {}).map(([role, count]) => (
              <div key={role} className="flex items-center justify-between text-sm">
                <span>{titleCase(role)}</span>
                <span className="font-mono tabular-nums">{count}</span>
              </div>
            ))}
            {can("system:read") && (
              <div className="space-y-2 border-t pt-3">
                <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">Services</p>
                {services.data?.services.map((svc) => (
                  <div key={svc.name} className="flex items-center justify-between text-sm">
                    <span>{titleCase(svc.name)}</span>
                    <StatusBadge status={svc.status} />
                  </div>
                )) ?? <Skeleton className="h-20 w-full" />}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent calls</CardTitle>
          {can("calls:read") && (
            <CardAction>
              <Button variant="outline" size="sm" nativeButton={false} render={<Link href="/calls" />}>
                View all
              </Button>
            </CardAction>
          )}
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Party</TableHead>
                <TableHead>Direction</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Handled by</TableHead>
                <TableHead className="text-right">Duration</TableHead>
                <TableHead className="text-right">When</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {s?.recent_calls.length ? (
                s.recent_calls.map((call) => (
                  <TableRow key={call.id}>
                    <TableCell className="font-medium">{callParty(call)}</TableCell>
                    <TableCell>{titleCase(call.direction)}</TableCell>
                    <TableCell><StatusBadge status={call.status} /></TableCell>
                    <TableCell><StatusBadge status={call.handled_by} label={call.handled_by === "ai" ? "AI agent" : call.answered_by?.full_name ?? "Human"} /></TableCell>
                    <TableCell className="text-right font-mono">{formatDuration(call.duration_seconds)}</TableCell>
                    <TableCell className="text-right text-muted-foreground">{timeAgo(call.started_at)}</TableCell>
                  </TableRow>
                ))
              ) : (
                <TableRow>
                  <TableCell colSpan={6} className="h-20 text-center text-muted-foreground">
                    {summary.isPending ? "Loading…" : "No calls yet."}
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
