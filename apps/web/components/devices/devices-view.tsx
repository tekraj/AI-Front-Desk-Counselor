"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Headset, KeyRound, MoreHorizontal, Pencil, Plus, RefreshCw, RotateCw, Server, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/confirm-dialog";
import { EmptyState } from "@/components/common/empty-state";
import { PageHeader } from "@/components/common/page-header";
import { SimpleSelect } from "@/components/common/simple-select";
import { StatCard } from "@/components/common/stat-card";
import { StatusBadge } from "@/components/common/status-badge";
import { useAuth } from "@/components/providers/auth-provider";
import { CredentialsList } from "@/components/telephony/credentials-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { errorMessage } from "@/lib/api";
import type { DeviceType, SipCredentials, SipDevice } from "@/lib/types";
import { telephonyService } from "@/services/calls";

import { DEVICE_TYPES, DeviceDialog } from "./device-dialog";

export function DevicesView() {
  const { can } = useAuth();
  const manage = can("devices:manage");
  const queryClient = useQueryClient();
  const [type, setType] = useState("");
  const [dialog, setDialog] = useState<{ open: boolean; device: SipDevice | null }>({ open: false, device: null });
  const [creds, setCreds] = useState<SipCredentials | null>(null);
  const [confirm, setConfirm] = useState<{ kind: "delete" | "rotate"; device: SipDevice } | null>(null);

  const status = useQuery({ queryKey: ["telephony", "status"], queryFn: () => telephonyService.status(), refetchInterval: 30_000 });
  const devices = useQuery({
    queryKey: ["telephony", "devices", type],
    queryFn: () => telephonyService.devices((type || undefined) as DeviceType | undefined),
    refetchInterval: 30_000,
  });

  const sync = useMutation({
    mutationFn: () => telephonyService.sync(),
    onSuccess: (r) => {
      toast.success(r.message);
      queryClient.invalidateQueries({ queryKey: ["telephony"] });
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
  const showCreds = useMutation({
    mutationFn: (d: SipDevice) => telephonyService.credentials(d.id),
    onSuccess: setCreds,
    onError: (err) => toast.error(errorMessage(err)),
  });
  const act = useMutation({
    mutationFn: ({ kind, device }: { kind: "delete" | "rotate"; device: SipDevice }) =>
      kind === "delete" ? telephonyService.deleteDevice(device.id) : telephonyService.rotateSecret(device.id),
    onSuccess: (_, { kind, device }) => {
      toast.success(kind === "delete" ? "Device deleted" : "Password rotated. Update the phone's configuration.");
      setConfirm(null);
      queryClient.invalidateQueries({ queryKey: ["telephony"] });
      if (kind === "rotate") showCreds.mutate(device);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const s = status.data;
  return (
    <div className="space-y-6">
      <PageHeader
        title="Telephony Devices"
        description="SIP accounts for browsers, phones and GSM gateways."
        actions={
          manage && (
            <>
              <Button variant="outline" onClick={() => sync.mutate()} disabled={sync.isPending}>
                <RefreshCw className={sync.isPending ? "animate-spin" : undefined} /> Sync to PBX
              </Button>
              <Button onClick={() => setDialog({ open: true, device: null })}>
                <Plus /> New device
              </Button>
            </>
          )
        }
      />
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          label="PBX"
          icon={Server}
          loading={status.isPending}
          value={<StatusBadge status={s?.ari_connected ? "online" : s?.enabled === false ? "disabled" : "offline"} label={s?.ari_connected ? "Connected" : s?.enabled === false ? "Disabled" : "Disconnected"} />}
          hint={s?.asterisk_version ? `Asterisk ${s.asterisk_version}` : undefined}
        />
        <StatCard label="Registered devices" icon={Headset} loading={status.isPending} value={`${s?.registered_devices ?? 0} / ${s?.total_devices ?? 0}`} />
        <StatCard label="Outbound gateway" icon={RotateCw} loading={status.isPending} value={s?.default_outbound_gateway ?? "None"} hint="Route used for external numbers" />
      </div>
      <Card>
        <CardContent className="space-y-4">
          <SimpleSelect value={type} onChange={setType} allLabel="All device types" options={DEVICE_TYPES} className="w-56" />
          {devices.isPending ? (
            <Skeleton className="h-64" />
          ) : !devices.data?.length ? (
            <EmptyState icon={Headset} title="No devices" description="Browser softphones are created automatically; add phones and gateways here." />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Extension</TableHead>
                  <TableHead>Device</TableHead>
                  <TableHead>Owner</TableHead>
                  <TableHead>Registration</TableHead>
                  <TableHead>Flags</TableHead>
                  <TableHead className="w-10" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {devices.data.map((d) => (
                  <TableRow key={d.id} className={d.is_active ? undefined : "opacity-60"}>
                    <TableCell className="font-mono">{d.extension}</TableCell>
                    <TableCell>
                      <div className="font-medium">{d.name}</div>
                      <div className="text-xs text-muted-foreground">{DEVICE_TYPES.find((t) => t.value === d.device_type)?.label}</div>
                    </TableCell>
                    <TableCell className="text-sm">{d.user?.full_name ?? <span className="text-muted-foreground">Shared</span>}</TableCell>
                    <TableCell>
                      <StatusBadge status={d.registration === "online" ? "online" : d.registration ?? "unknown"} />
                      {d.sync_error && <p className="mt-1 max-w-48 truncate text-xs text-destructive" title={d.sync_error}>{d.sync_error}</p>}
                    </TableCell>
                    <TableCell className="space-x-1">
                      {d.is_default_outbound && <Badge>Default outbound</Badge>}
                      {d.ring_on_inbound && <Badge variant="secondary">Rings inbound</Badge>}
                      {!d.is_active && <Badge variant="outline">Inactive</Badge>}
                    </TableCell>
                    <TableCell>
                      <DropdownMenu>
                        <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label="Actions" />}>
                          <MoreHorizontal />
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onClick={() => showCreds.mutate(d)}><KeyRound /> Credentials</DropdownMenuItem>
                          {manage && (
                            <>
                              <DropdownMenuItem onClick={() => setDialog({ open: true, device: d })}><Pencil /> Edit</DropdownMenuItem>
                              <DropdownMenuItem onClick={() => setConfirm({ kind: "rotate", device: d })}><RotateCw /> Rotate password</DropdownMenuItem>
                              <DropdownMenuSeparator />
                              <DropdownMenuItem variant="destructive" onClick={() => setConfirm({ kind: "delete", device: d })}><Trash2 /> Delete</DropdownMenuItem>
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
        </CardContent>
      </Card>

      <DeviceDialog open={dialog.open} device={dialog.device} onOpenChange={(open) => setDialog((d) => ({ ...d, open }))} />
      <Dialog open={!!creds} onOpenChange={(o) => !o && setCreds(null)}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>SIP credentials · ext {creds?.extension}</DialogTitle>
            <DialogDescription>Enter these in the phone&apos;s SIP app or gateway. Treat the password like any other secret.</DialogDescription>
          </DialogHeader>
          {creds && <CredentialsList creds={creds} />}
        </DialogContent>
      </Dialog>
      <ConfirmDialog
        open={!!confirm}
        onOpenChange={(o) => !o && setConfirm(null)}
        title={confirm?.kind === "delete" ? `Delete ${confirm.device.name}?` : `Rotate password for ${confirm?.device.name}?`}
        description={
          confirm?.kind === "delete"
            ? "The SIP account is removed from the PBX immediately. Call history is kept."
            : "The device will stop registering until it is configured with the new password."
        }
        confirmLabel={confirm?.kind === "delete" ? "Delete" : "Rotate"}
        destructive={confirm?.kind === "delete"}
        pending={act.isPending}
        onConfirm={() => confirm && act.mutate(confirm)}
      />
    </div>
  );
}
