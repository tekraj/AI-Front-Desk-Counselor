"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Bot, Ear, EarOff, Eye, Loader2, ShieldCheck, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Transcript } from "@/components/calls/transcript";
import { EmptyState } from "@/components/common/empty-state";
import { PageHeader } from "@/components/common/page-header";
import { SimpleSelect } from "@/components/common/simple-select";
import { StatusBadge } from "@/components/common/status-badge";
import { useAuth } from "@/components/providers/auth-provider";
import { useChannel } from "@/components/providers/realtime-provider";
import { useSoftphone } from "@/components/providers/softphone-provider";
import { ActiveCallsTable } from "@/components/telephony/frontdesk-view";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { useNow } from "@/hooks/use-now";
import { errorMessage } from "@/lib/api";
import { callParty } from "@/lib/calls";
import { formatDuration } from "@/lib/format";
import { ACTIVE_CALL_STATUSES, type Call, type TranscriptSegment } from "@/lib/types";
import { callsService, telephonyService } from "@/services/calls";

const MAX_PANELS = 4;

export function MonitoringView() {
  const [filter, setFilter] = useState("");
  const [open, setOpen] = useState<string[]>([]);
  const active = useQuery({
    queryKey: ["calls", "active", filter],
    queryFn: () => callsService.active(filter === "ai" ? "ai" : filter === "human" ? "human" : undefined),
    refetchInterval: 15_000,
  });

  const toggle = (id: string) =>
    setOpen((cur) => {
      if (cur.includes(id)) return cur.filter((x) => x !== id);
      if (cur.length >= MAX_PANELS) {
        toast.warning(`You can watch up to ${MAX_PANELS} calls at once.`);
        return cur;
      }
      return [...cur, id];
    });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Live Monitoring"
        description="Watch live calls, follow transcripts in real time and listen in silently."
      />
      <Alert>
        <ShieldCheck />
        <AlertDescription className="text-xs">
          Monitoring requires the <code>calls:monitor</code> permission and is logged. Listening is one-way: callers and agents
          cannot hear you. Make sure callers are informed that calls may be monitored, as required by your policy and local law.
        </AlertDescription>
      </Alert>
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><Activity className="size-4" /> Live calls</CardTitle>
          <CardDescription>Open up to {MAX_PANELS} monitor panels side by side.</CardDescription>
          <CardAction>
            <SimpleSelect
              value={filter}
              onChange={setFilter}
              allLabel="All calls"
              options={[{ value: "ai", label: "AI agent calls" }, { value: "human", label: "Operator calls" }]}
            />
          </CardAction>
        </CardHeader>
        <CardContent>
          {active.isPending ? (
            <Skeleton className="h-24" />
          ) : !active.data?.length ? (
            <EmptyState icon={Activity} title="No live calls" description="Calls appear here the moment they start." />
          ) : (
            <ActiveCallsTable
              calls={active.data}
              extra={(c) => (
                <Button size="sm" variant={open.includes(c.id) ? "secondary" : "outline"} onClick={() => toggle(c.id)}>
                  <Eye /> {open.includes(c.id) ? "Watching" : "Watch"}
                </Button>
              )}
            />
          )}
        </CardContent>
      </Card>
      {open.length > 0 && (
        <div className="grid gap-4 xl:grid-cols-2">
          {open.map((id) => (
            <MonitorPanel key={id} callId={id} onClose={() => toggle(id)} />
          ))}
        </div>
      )}
    </div>
  );
}

function MonitorPanel({ callId, onClose }: { callId: string; onClose: () => void }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const softphone = useSoftphone();
  const [partial, setPartial] = useState<TranscriptSegment | null>(null);
  const [listenVia, setListenVia] = useState("browser");
  const [monitorLeg, setMonitorChannel] = useState<string | null>(null);

  const detailKey = ["calls", "detail", callId];
  const detail = useQuery({ queryKey: detailKey, queryFn: () => callsService.get(callId) });
  const devices = useQuery({ queryKey: ["telephony", "devices", "mine"], queryFn: () => telephonyService.myDevices() });

  useChannel<Call | TranscriptSegment>(`monitor:call_${callId}`, (event) => {
    if (event.type === "call.transcript") {
      const seg = event.data as TranscriptSegment;
      if (!seg.is_final) {
        setPartial(seg);
        return;
      }
      setPartial(null);
      queryClient.setQueryData(detailKey, (old: typeof detail.data) =>
        old && !old.transcript.some((s) => s.id === seg.id) ? { ...old, transcript: [...old.transcript, seg] } : old,
      );
    } else if (event.type.startsWith("call.")) {
      queryClient.setQueryData(detailKey, (old: typeof detail.data) => (old ? { ...old, ...(event.data as Call) } : old));
    }
  });

  const c = detail.data;
  const live = !!c && ACTIVE_CALL_STATUSES.includes(c.status);
  const now = useNow();
  const since = c?.answered_at ?? c?.started_at;
  const until = live ? now : c?.ended_at ? new Date(c.ended_at).getTime() : null;
  const elapsed = since && until ? Math.max(0, Math.floor((until - new Date(since).getTime()) / 1000)) : 0;
  // When the monitored call ends, Asterisk tears the spy leg down too.
  const monitorChannel = live ? monitorLeg : null;
  const listeningInBrowser = softphone.call?.purpose === "monitor" && softphone.callState !== "idle" && !!monitorChannel;

  const listen = useMutation({
    mutationFn: async () => {
      if (listenVia === "browser") {
        if (softphone.registration !== "registered") throw new Error("Your browser softphone is not connected.");
        if (softphone.callState !== "idle") throw new Error("Finish your current call first.");
        softphone.expectCall("monitor", c ? callParty(c) : "call");
        return callsService.monitor(callId);
      }
      return callsService.monitor(callId, listenVia);
    },
    onSuccess: (res) => {
      setMonitorChannel(res.monitor_channel_id);
      if (listenVia !== "browser") toast.success(`Your device (ext ${res.extension}) will ring. Answer to listen.`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
  const stop = useMutation({
    mutationFn: async () => {
      if (monitorChannel) await callsService.stopMonitor(monitorChannel).catch(() => undefined);
      if (softphone.call?.purpose === "monitor") await softphone.hangup();
    },
    onSettled: () => setMonitorChannel(null),
  });

  const listenOptions = [
    { value: "browser", label: "This browser" },
    ...(devices.data ?? []).filter((d) => d.device_type !== "webrtc" && d.is_active).map((d) => ({ value: d.id, label: `${d.name} (${d.extension})` })),
  ];

  return (
    <Card className="flex flex-col">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {c?.handled_by === "ai" && <Bot className="size-4 text-violet-500" />}
          {c ? callParty(c) : "Loading…"}
        </CardTitle>
        <CardDescription className="flex flex-wrap items-center gap-2">
          {c && <StatusBadge status={c.status} pulse={live} />}
          <span className="font-mono">{formatDuration(elapsed)}</span>
          {c?.agent_state && <span>· agent: {c.agent_state}</span>}
          {c?.answered_by && <span>· {c.answered_by.id === user?.id ? "you" : c.answered_by.full_name}</span>}
        </CardDescription>
        <CardAction>
          <Button variant="ghost" size="icon-sm" aria-label="Close panel" onClick={onClose}><X /></Button>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-3">
        <ScrollArea className="h-64 rounded-md border p-3">
          {c ? (
            <Transcript segments={c.transcript} partial={partial} autoScroll empty="Waiting for transcript… (live transcripts are published by AI agents and the transcription pipeline)" />
          ) : (
            <Skeleton className="h-full" />
          )}
        </ScrollArea>
        {live && (
          <div className="flex flex-wrap items-center gap-2">
            {monitorChannel ? (
              <>
                <span className="flex items-center gap-1.5 text-sm text-violet-600">
                  <Ear className="size-4" /> {listeningInBrowser ? "Listening in browser" : "Monitor leg active"}
                </span>
                <Button size="sm" variant="outline" onClick={() => stop.mutate()} disabled={stop.isPending}>
                  <EarOff /> Stop listening
                </Button>
              </>
            ) : (
              <>
                <SimpleSelect value={listenVia} onChange={setListenVia} options={listenOptions} className="w-48" />
                <Button size="sm" onClick={() => listen.mutate()} disabled={listen.isPending}>
                  {listen.isPending ? <Loader2 className="animate-spin" /> : <Ear />} Listen
                </Button>
              </>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
