"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Ear, Mic, MicOff, Pause, Phone, PhoneIncoming, PhoneOff, Play } from "lucide-react";
import { toast } from "sonner";

import { useAuth } from "@/components/providers/auth-provider";
import { useChannel } from "@/components/providers/realtime-provider";
import { useSoftphone } from "@/components/providers/softphone-provider";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useNow } from "@/hooks/use-now";
import { formatDuration } from "@/lib/format";
import type { Call, ChatSession, RealtimeEvent } from "@/lib/types";

function useElapsed(startedAt: number | null) {
  const now = useNow();
  return startedAt && now ? Math.max(0, Math.floor((now - startedAt) / 1000)) : 0;
}

/** Ringing dialog for calls delivered to this user's browser softphone. */
export function IncomingCallDialog() {
  const { callState, call, answer, decline } = useSoftphone();
  const open = callState === "incoming" && !!call;
  return (
    <Dialog open={open} onOpenChange={(o) => !o && decline()}>
      <DialogContent showCloseButton={false} className="sm:max-w-sm">
        <DialogHeader className="items-center text-center">
          <div className="mb-2 flex size-14 animate-pulse items-center justify-center rounded-full bg-emerald-500/15 text-emerald-600">
            <PhoneIncoming className="size-6" />
          </div>
          <DialogTitle className="text-lg">Incoming call</DialogTitle>
          <DialogDescription className="text-base">
            <span className="block font-medium text-foreground">{call?.remoteName ?? "Unknown caller"}</span>
            <span className="font-mono">{call?.remoteNumber}</span>
          </DialogDescription>
        </DialogHeader>
        <div className="mt-2 grid grid-cols-2 gap-3">
          <Button variant="destructive" size="lg" onClick={() => decline()}>
            <PhoneOff /> Decline
          </Button>
          <Button size="lg" className="bg-emerald-600 text-white hover:bg-emerald-600/90" onClick={() => answer()}>
            <Phone /> Answer
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** Floating control bar while a softphone call is connecting/active. */
export function ActiveCallBar() {
  const { callState, call, hangup, toggleMute, toggleHold } = useSoftphone();
  const elapsed = useElapsed(call?.startedAt ?? null);
  if (!call || (callState !== "active" && callState !== "connecting")) return null;
  const monitoring = call.purpose === "monitor";
  return (
    <div className="fixed bottom-4 left-1/2 z-50 flex -translate-x-1/2 items-center gap-3 rounded-full border bg-background/95 py-2 pr-2 pl-4 shadow-lg backdrop-blur">
      <span className={`size-2 rounded-full ${callState === "active" ? "animate-pulse bg-emerald-500" : "bg-amber-500"}`} />
      <div className="text-sm leading-tight">
        <div className="flex items-center gap-1.5 font-medium">
          {monitoring && <Ear className="size-3.5 text-violet-500" />}
          {monitoring ? `Listening: ${call.remoteName ?? "call"}` : call.remoteName ?? call.remoteNumber}
        </div>
        <div className="font-mono text-xs text-muted-foreground">
          {callState === "connecting" ? "Connecting…" : formatDuration(elapsed)}
          {call.held && " · on hold"}
        </div>
      </div>
      {!monitoring && (
        <>
          <Button variant="outline" size="icon" aria-label={call.muted ? "Unmute" : "Mute"} onClick={toggleMute}>
            {call.muted ? <MicOff /> : <Mic />}
          </Button>
          <Button variant="outline" size="icon" aria-label={call.held ? "Resume" : "Hold"} onClick={() => toggleHold()}>
            {call.held ? <Play /> : <Pause />}
          </Button>
        </>
      )}
      <Button variant="destructive" size="icon" aria-label="Hang up" className="rounded-full" onClick={() => hangup()}>
        <PhoneOff />
      </Button>
    </div>
  );
}

/** Global realtime listeners: cache invalidation + notifications. */
export function LiveNotifications() {
  const { can } = useAuth();
  const queryClient = useQueryClient();

  useChannel<Call>(can("calls:read") ? "calls:events" : null, (event) => {
    queryClient.invalidateQueries({ queryKey: ["calls"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    const call = event.data;
    if (event.type === "call.created" && call.direction === "inbound") {
      toast.info(`Incoming call from ${call.caller_name ?? call.caller_number ?? "unknown"}`, {
        description: call.handled_by === "ai" ? "Routed to the AI agent" : "Ringing front-desk operators",
      });
    }
  });

  useChannel<ChatSession>(can("chat:read") ? "chat:inbox" : null, (event: RealtimeEvent<ChatSession>) => {
    queryClient.invalidateQueries({ queryKey: ["chat", "sessions"] });
    queryClient.invalidateQueries({ queryKey: ["chat", "stats"] });
    if (event.type.startsWith("chat.session")) {
      queryClient.setQueryData(["chat", "session", event.data.id], event.data);
    }
    if (event.type === "chat.session.created") {
      toast.message("New website chat", {
        description: event.data.visitor_name ?? event.data.source_site ?? "Visitor",
      });
    }
  });

  useChannel(can("dashboard:read") ? "dashboard:events" : null, (event) => {
    if (event.type.startsWith("document.")) queryClient.invalidateQueries({ queryKey: ["documents"] });
    if (event.type.startsWith("user.")) queryClient.invalidateQueries({ queryKey: ["users"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard", "summary"] });
  });

  return null;
}
