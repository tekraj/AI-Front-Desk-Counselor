"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Delete, Info, Phone, PhoneForwarded, PhoneIncoming, PhoneOff, PhoneOutgoing, RefreshCw, Smartphone,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/common/page-header";
import { SimpleSelect } from "@/components/common/simple-select";
import { StatusBadge } from "@/components/common/status-badge";
import { useAuth } from "@/components/providers/auth-provider";
import { useSoftphone } from "@/components/providers/softphone-provider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { errorMessage } from "@/lib/api";
import { callNumber, callParty } from "@/lib/calls";
import { formatDuration, formatSmart, timeAgo, titleCase } from "@/lib/format";
import type { Call } from "@/lib/types";
import { callsService, telephonyService } from "@/services/calls";

const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"];
const BROWSER = "browser";

export function FrontDeskView() {
  const { user, can } = useAuth();
  const softphone = useSoftphone();
  const [number, setNumber] = useState("");
  const [via, setVia] = useState(BROWSER);

  const status = useQuery({ queryKey: ["telephony", "status"], queryFn: () => telephonyService.status(), refetchInterval: 30_000 });
  const myDevices = useQuery({
    // Registration state is part of the key so the list refreshes when this browser (un)registers.
    queryKey: ["telephony", "devices", "mine", softphone.registration],
    queryFn: () => telephonyService.myDevices(),
    refetchInterval: 30_000,
  });
  const active = useQuery({ queryKey: ["calls", "active"], queryFn: () => callsService.active(), refetchInterval: 20_000 });
  const recent = useQuery({
    queryKey: ["calls", "list", { page_size: 10 }],
    queryFn: () => callsService.list({ page_size: 10 }),
  });

  const otherDevices = (myDevices.data ?? []).filter((d) => d.device_type !== "webrtc" && d.is_active);
  const inCall = softphone.callState !== "idle";

  const dial = useMutation({
    mutationFn: async (destination: string) => {
      if (via === BROWSER) {
        if (softphone.registration !== "registered") throw new Error("Browser softphone is not connected yet.");
        // The PBX rings our softphone first; auto-answer that leg, then it dials out.
        softphone.expectCall("call", destination);
        return callsService.outbound(destination);
      }
      return callsService.outbound(destination, via);
    },
    onSuccess: (_call, destination) => {
      toast.success(via === BROWSER ? `Calling ${destination}…` : `Your device will ring first, then ${destination} is dialled.`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
  const hangup = useMutation({
    mutationFn: (call: Call) => callsService.hangup(call.id),
    onError: (err) => toast.error(errorMessage(err)),
  });
  const reject = useMutation({
    mutationFn: (call: Call) => callsService.reject(call.id),
    onError: (err) => toast.error(errorMessage(err)),
  });

  const press = (key: string) => {
    if (inCall && softphone.callState === "active") softphone.sendDtmf(key);
    else setNumber((n) => (n + key).slice(0, 20));
  };

  const ringing = (active.data ?? []).filter((c) => c.direction === "inbound" && c.status === "ringing");
  const mineOrAll = (active.data ?? []).filter(
    (c) => can("calls:control") || c.initiated_by?.id === user?.id || c.answered_by?.id === user?.id,
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="FrontDesk"
        description="Place and receive calls from your browser or a paired phone."
        actions={
          <div className="flex items-center gap-2 text-sm">
            <StatusBadge
              status={softphone.registration === "registered" ? "online" : softphone.registration}
              label={
                softphone.registration === "registered"
                  ? `Softphone ready · ext ${softphone.credentials?.extension}`
                  : `Softphone ${softphone.registration}`
              }
              pulse={softphone.registration === "registered"}
            />
            {softphone.registration !== "registered" && (
              <Button variant="outline" size="sm" onClick={softphone.reconnect}>
                <RefreshCw /> Reconnect
              </Button>
            )}
          </div>
        }
      />

      {status.data && !status.data.ari_connected && (
        <Alert variant="destructive">
          <Info />
          <AlertTitle>PBX not connected</AlertTitle>
          <AlertDescription>The API gateway cannot reach Asterisk (ARI). Calls cannot be placed until it reconnects.</AlertDescription>
        </Alert>
      )}
      {status.data && status.data.ari_connected && !status.data.default_outbound_gateway && (
        <Alert>
          <Info />
          <AlertTitle>No outbound gateway configured</AlertTitle>
          <AlertDescription>
            Internal extensions work, but calls to external numbers need a GSM gateway, USB modem or SIP trunk.
            {can("devices:manage") ? (
              <> Add one under <Link className="underline" href="/devices">Telephony devices</Link>.</>
            ) : (
              " Ask an administrator to add one."
            )}
          </AlertDescription>
        </Alert>
      )}
      {softphone.error && softphone.registration !== "registered" && (
        <Alert variant="destructive">
          <Info />
          <AlertTitle>Softphone problem</AlertTitle>
          <AlertDescription>{softphone.error}</AlertDescription>
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Dialer</CardTitle>
            <CardDescription>{inCall ? "Keypad sends DTMF tones during the call." : "Local or international numbers, or an internal extension."}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="relative">
              <Input
                value={number}
                inputMode="tel"
                placeholder="+977 98…"
                className="h-12 pr-10 text-center font-mono text-xl tracking-wider"
                onChange={(e) => setNumber(e.target.value.replace(/[^\d+*#]/g, "").slice(0, 20))}
                onKeyDown={(e) => e.key === "Enter" && number && !inCall && dial.mutate(number)}
              />
              {number && (
                <Button variant="ghost" size="icon-sm" className="absolute top-1/2 right-1.5 -translate-y-1/2" aria-label="Delete digit" onClick={() => setNumber((n) => n.slice(0, -1))}>
                  <Delete />
                </Button>
              )}
            </div>
            <div className="grid grid-cols-3 gap-2">
              {KEYS.map((k) => (
                <Button key={k} variant="outline" className="h-12 font-mono text-lg" onClick={() => press(k)}>
                  {k}
                </Button>
              ))}
            </div>
            <div className="grid gap-1.5">
              <Label>Call using</Label>
              <SimpleSelect
                value={via}
                onChange={setVia}
                options={[
                  { value: BROWSER, label: "This browser (WebRTC)" },
                  ...otherDevices.map((d) => ({ value: d.id, label: `${d.name} · ext ${d.extension}` })),
                ]}
              />
            </div>
            {inCall ? (
              <Button variant="destructive" size="lg" className="w-full" onClick={() => softphone.hangup()}>
                <PhoneOff /> End call
              </Button>
            ) : (
              <Button
                size="lg"
                className="w-full bg-emerald-600 text-white hover:bg-emerald-600/90"
                disabled={!number || dial.isPending}
                onClick={() => dial.mutate(number)}
              >
                <Phone /> Call
              </Button>
            )}
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <PhoneIncoming className="size-4" /> Ringing now
              </CardTitle>
              <CardDescription>Inbound calls waiting for an operator. Your browser rings automatically when you are online.</CardDescription>
            </CardHeader>
            <CardContent>
              {ringing.length === 0 ? (
                <p className="text-sm text-muted-foreground">No calls waiting.</p>
              ) : (
                <div className="space-y-2">
                  {ringing.map((c) => (
                    <div key={c.id} className="flex items-center gap-3 rounded-md border p-3">
                      <span className="size-2 animate-pulse rounded-full bg-emerald-500" />
                      <div className="flex-1">
                        <div className="font-medium">{callParty(c)}</div>
                        <div className="text-xs text-muted-foreground">{callNumber(c)} · {timeAgo(c.started_at)}</div>
                      </div>
                      <Button size="sm" variant="outline" onClick={() => reject.mutate(c)}>
                        <PhoneOff /> Reject
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Active calls</CardTitle>
              <CardDescription>{can("calls:control") ? "All live calls in the organisation." : "Calls you placed or answered."}</CardDescription>
            </CardHeader>
            <CardContent>
              {active.isPending ? (
                <Skeleton className="h-24" />
              ) : mineOrAll.length === 0 ? (
                <p className="text-sm text-muted-foreground">No active calls.</p>
              ) : (
                <ActiveCallsTable calls={mineOrAll} onHangup={(c) => hangup.mutate(c)} />
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Recent calls</CardTitle>
            <CardAction>
              {can("calls:read") && (
                <Button variant="outline" size="sm" nativeButton={false} render={<Link href="/calls" />}>History</Button>
              )}
            </CardAction>
          </CardHeader>
          <CardContent className="space-y-1">
            {recent.data?.items.length ? (
              recent.data.items.map((c) => (
                <div key={c.id} className="flex items-center gap-3 rounded-md px-2 py-2 hover:bg-muted/50">
                  {c.direction === "inbound" ? <PhoneIncoming className="size-4 text-blue-600" /> : <PhoneOutgoing className="size-4 text-emerald-600" />}
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium">{callParty(c)}</div>
                    <div className="text-xs text-muted-foreground">{formatSmart(c.started_at)} · {formatDuration(c.duration_seconds)}</div>
                  </div>
                  <StatusBadge status={c.status} />
                  {callNumber(c) && !inCall && (
                    <Button variant="ghost" size="icon-sm" aria-label="Call back" onClick={() => setNumber(callNumber(c) ?? "")}>
                      <PhoneForwarded />
                    </Button>
                  )}
                </div>
              ))
            ) : (
              <p className="text-sm text-muted-foreground">{recent.isPending ? "Loading…" : "No calls yet."}</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><Smartphone className="size-4" /> Phones & devices</CardTitle>
            <CardDescription>Devices assigned to you. Pair a mobile SIP app (Linphone, Zoiper) to take calls on your phone.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {myDevices.data?.map((d) => (
              <div key={d.id} className="flex items-center justify-between rounded-md border p-2.5 text-sm">
                <div>
                  <div className="font-medium">{d.name}</div>
                  <div className="text-xs text-muted-foreground">{titleCase(d.device_type)} · ext {d.extension}{d.ring_on_inbound ? " · rings on inbound" : ""}</div>
                </div>
                <StatusBadge status={d.registration === "online" ? "online" : "offline"} label={d.registration ?? "unknown"} />
              </div>
            ))}
            <Alert>
              <Info />
              <AlertTitle>About mobile phones</AlertTitle>
              <AlertDescription className="space-y-1 text-xs">
                <p>
                  A phone running a SIP app joins the PBX like any desk phone: it can answer inbound calls and place calls
                  <em> through the PBX</em>, which then needs a gateway to reach real phone numbers.
                </p>
                <p>
                  Calls over a phone&apos;s own SIM need dedicated hardware: a GSM/VoIP gateway (e.g. GoIP, Dinstar) or a
                  USB 3G modem with chan_dongle. Pairing an ordinary Android/iPhone does not let the server use its
                  cellular line. Ask an administrator to provision a device under Telephony devices.
                </p>
              </AlertDescription>
            </Alert>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export function ActiveCallsTable({ calls, onHangup, extra }: { calls: Call[]; onHangup?: (c: Call) => void; extra?: (c: Call) => React.ReactNode }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Party</TableHead>
          <TableHead>Direction</TableHead>
          <TableHead>Status</TableHead>
          <TableHead>Operator</TableHead>
          <TableHead className="text-right">Started</TableHead>
          <TableHead />
        </TableRow>
      </TableHeader>
      <TableBody>
        {calls.map((c) => (
          <TableRow key={c.id}>
            <TableCell>
              <div className="font-medium">{callParty(c)}</div>
              <div className="font-mono text-xs text-muted-foreground">{callNumber(c)}</div>
            </TableCell>
            <TableCell>{titleCase(c.direction)}</TableCell>
            <TableCell><StatusBadge status={c.status} pulse={c.status === "in_progress"} /></TableCell>
            <TableCell className="text-sm">
              {c.handled_by === "ai" ? <StatusBadge status="ai" label="AI agent" /> : c.answered_by?.full_name ?? c.initiated_by?.full_name ?? c.operator_extension ?? "-"}
            </TableCell>
            <TableCell className="text-right text-sm text-muted-foreground">{timeAgo(c.started_at)}</TableCell>
            <TableCell className="space-x-1 text-right whitespace-nowrap">
              {extra?.(c)}
              {onHangup && (
                <Button size="sm" variant="ghost" className="text-destructive" onClick={() => onHangup(c)}>
                  <PhoneOff /> End
                </Button>
              )}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
