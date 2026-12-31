"use client";

import { Copy, Eye, EyeOff } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import type { SipCredentials } from "@/lib/types";

function Row({ label, value, secret }: { label: string; value: string; secret?: boolean }) {
  const [shown, setShown] = useState(!secret);
  return (
    <div className="flex items-center justify-between gap-2 py-1.5 text-sm">
      <span className="text-muted-foreground">{label}</span>
      <span className="flex min-w-0 items-center gap-1">
        <code className="truncate rounded bg-muted px-1.5 py-0.5 text-xs">{shown ? value : "••••••••••••"}</code>
        {secret && (
          <Button variant="ghost" size="icon-xs" aria-label={shown ? "Hide" : "Show"} onClick={() => setShown((s) => !s)}>
            {shown ? <EyeOff /> : <Eye />}
          </Button>
        )}
        <Button
          variant="ghost"
          size="icon-xs"
          aria-label={`Copy ${label}`}
          onClick={() => navigator.clipboard.writeText(value).then(() => toast.success(`${label} copied`))}
        >
          <Copy />
        </Button>
      </span>
    </div>
  );
}

/** SIP account details for pairing a softphone app (Linphone, Zoiper, …). */
export function CredentialsList({ creds }: { creds: SipCredentials }) {
  return (
    <div className="divide-y rounded-md border px-3">
      <Row label="Username / extension" value={creds.username} />
      <Row label="Password" value={creds.password} secret />
      <Row label="Domain / server" value={creds.domain} />
      <Row label="SIP URI" value={creds.sip_uri} />
      {creds.ws_url && <Row label="WebSocket" value={creds.ws_url} />}
      <p className="py-2 text-xs text-muted-foreground">{creds.transport_hint}</p>
    </div>
  );
}
