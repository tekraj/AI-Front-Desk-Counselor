"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { SimpleSelect } from "@/components/common/simple-select";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/lib/api";
import type { DeviceType, SipDevice } from "@/lib/types";
import { telephonyService } from "@/services/calls";
import { usersService } from "@/services/users";

export const DEVICE_TYPES: { value: DeviceType; label: string; hint: string }[] = [
  { value: "mobile", label: "Mobile SIP app", hint: "Linphone/Zoiper on a staff phone (Wi-Fi or mobile data). Rings for inbound calls; dials out through the PBX." },
  { value: "softphone", label: "Desk / softphone", hint: "IP desk phone or desktop softphone on the LAN." },
  { value: "gateway", label: "GSM gateway / trunk", hint: "GoIP/Dinstar GSM gateway or USB-modem bridge that registers to the PBX. Used as the route for external numbers." },
  { value: "webrtc", label: "Browser (WebRTC)", hint: "Normally auto-created per operator when they open the console." },
];

export function DeviceDialog({ open, device, onOpenChange }: { open: boolean; device: SipDevice | null; onOpenChange: (o: boolean) => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        {open && <DeviceForm key={device?.id ?? "new"} device={device} onClose={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  );
}

function DeviceForm({ device, onClose }: { device: SipDevice | null; onClose: () => void }) {
  const queryClient = useQueryClient();
  const editing = !!device;
  const [name, setName] = useState(device?.name ?? "");
  const [type, setType] = useState<DeviceType>(device?.device_type ?? "mobile");
  const [extension, setExtension] = useState(device?.extension ?? "");
  const [userId, setUserId] = useState(device?.user?.id ?? "");
  const [ring, setRing] = useState(device?.ring_on_inbound ?? true);
  const [defaultOut, setDefaultOut] = useState(device?.is_default_outbound ?? false);
  const [active, setActive] = useState(device?.is_active ?? true);
  const [description, setDescription] = useState(device?.description ?? "");
  const users = useQuery({ queryKey: ["users", "all-for-devices"], queryFn: () => usersService.list({ page_size: 100, status: "active" }) });

  const save = useMutation({
    mutationFn: () => {
      const common = {
        name: name.trim(),
        user_id: type === "gateway" ? null : userId || null,
        ring_on_inbound: type === "gateway" ? false : ring,
        is_default_outbound: type === "gateway" ? defaultOut : false,
        description: description.trim() || null,
      };
      return editing
        ? telephonyService.updateDevice(device.id, { ...common, is_active: active })
        : telephonyService.createDevice({ ...common, device_type: type, extension: extension.trim() || null });
    },
    onSuccess: () => {
      toast.success(editing ? "Device updated" : "Device created. Open its credentials to configure the phone.");
      queryClient.invalidateQueries({ queryKey: ["telephony"] });
      onClose();
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const hint = DEVICE_TYPES.find((t) => t.value === type)?.hint;
  return (
    <>
        <DialogHeader>
          <DialogTitle>{editing ? `Edit ${device.name}` : "New SIP device"}</DialogTitle>
          <DialogDescription>Devices are SIP accounts on the PBX. The API gateway is the source of truth and pushes them to Asterisk.</DialogDescription>
        </DialogHeader>
        <div className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="grid gap-1.5">
              <Label htmlFor="dev-name">Name</Label>
              <Input id="dev-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Reception mobile" />
            </div>
            <div className="grid gap-1.5">
              <Label>Type</Label>
              <SimpleSelect value={type} onChange={(v) => setType(v as DeviceType)} options={DEVICE_TYPES} disabled={editing} />
            </div>
          </div>
          {hint && <p className="-mt-2 text-xs text-muted-foreground">{hint}</p>}
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="grid gap-1.5">
              <Label htmlFor="dev-ext">Extension</Label>
              <Input id="dev-ext" value={extension} onChange={(e) => setExtension(e.target.value.replace(/\D/g, ""))} placeholder="Auto-assign" disabled={editing} />
            </div>
            {type !== "gateway" && (
              <div className="grid gap-1.5">
                <Label>Assigned to</Label>
                <SimpleSelect
                  value={userId}
                  onChange={setUserId}
                  allLabel="Shared (no owner)"
                  options={(users.data?.items ?? []).map((u) => ({ value: u.id, label: u.full_name }))}
                />
              </div>
            )}
          </div>
          {type !== "gateway" ? (
            <label className="flex items-center justify-between gap-3 rounded-md border p-3 text-sm">
              <span>
                <span className="font-medium">Ring on inbound calls</span>
                <span className="block text-xs text-muted-foreground">Include this device when the front desk rings operators.</span>
              </span>
              <Switch checked={ring} onCheckedChange={setRing} />
            </label>
          ) : (
            <label className="flex items-center justify-between gap-3 rounded-md border p-3 text-sm">
              <span>
                <span className="font-medium">Default outbound route</span>
                <span className="block text-xs text-muted-foreground">External numbers are dialled through this gateway.</span>
              </span>
              <Switch checked={defaultOut} onCheckedChange={setDefaultOut} />
            </label>
          )}
          {editing && (
            <label className="flex items-center justify-between gap-3 rounded-md border p-3 text-sm">
              <span className="font-medium">Active</span>
              <Switch checked={active} onCheckedChange={setActive} />
            </label>
          )}
          <div className="grid gap-1.5">
            <Label htmlFor="dev-desc">Notes</Label>
            <Textarea id="dev-desc" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="SIM: NTC, IMEI…" />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={() => save.mutate()} disabled={!name.trim() || save.isPending}>
            {save.isPending && <Loader2 className="animate-spin" />} {editing ? "Save" : "Create device"}
          </Button>
        </DialogFooter>
    </>
  );
}
