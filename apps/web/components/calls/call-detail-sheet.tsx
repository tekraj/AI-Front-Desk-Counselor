"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, PlayCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/common/status-badge";
import { useAuth } from "@/components/providers/auth-provider";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/lib/api";
import { callParty } from "@/lib/calls";
import { formatDateTime, formatDuration, titleCase } from "@/lib/format";
import { callsService } from "@/services/calls";

import { Transcript } from "./transcript";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm">{children ?? "-"}</dd>
    </div>
  );
}

export function CallDetailSheet({ callId, onOpenChange }: { callId: string | null; onOpenChange: (o: boolean) => void }) {
  return (
    <Sheet open={!!callId} onOpenChange={onOpenChange}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-xl">
        {callId && <CallDetailBody key={callId} callId={callId} />}
      </SheetContent>
    </Sheet>
  );
}

function NotesEditor({ callId, initial }: { callId: string; initial: string }) {
  const queryClient = useQueryClient();
  const [notes, setNotes] = useState(initial);
  const saveNotes = useMutation({
    mutationFn: () => callsService.updateNotes(callId, notes.trim() || null),
    onSuccess: () => {
      toast.success("Notes saved");
      queryClient.invalidateQueries({ queryKey: ["calls"] });
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
  return (
    <div className="space-y-2">
      <p className="text-sm font-medium">Notes</p>
      <Textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Follow-up, outcome, programme of interest…" />
      <Button size="sm" onClick={() => saveNotes.mutate()} disabled={saveNotes.isPending || notes === initial}>
        {saveNotes.isPending && <Loader2 className="animate-spin" />} Save notes
      </Button>
    </div>
  );
}

function CallDetailBody({ callId }: { callId: string }) {
  const { can } = useAuth();
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const detail = useQuery({ queryKey: ["calls", "detail", callId], queryFn: () => callsService.get(callId) });

  useEffect(() => {
    return () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  const loadRecording = useMutation({
    mutationFn: () => callsService.recordingUrl(callId),
    onSuccess: setAudioUrl,
    onError: (err) => toast.error(errorMessage(err)),
  });

  const c = detail.data;
  return (
    <>
        <SheetHeader>
          <SheetTitle>{c ? callParty(c) : "Call"}</SheetTitle>
          <SheetDescription>{c && `${titleCase(c.direction)} call · ${formatDateTime(c.started_at)}`}</SheetDescription>
        </SheetHeader>
        {!c ? (
          <div className="space-y-3 px-4"><Skeleton className="h-32" /><Skeleton className="h-48" /></div>
        ) : (
          <div className="space-y-5 px-4 pb-6">
            <dl className="grid grid-cols-2 gap-4">
              <Field label="Status"><StatusBadge status={c.status} /></Field>
              <Field label="Handled by"><StatusBadge status={c.handled_by} label={c.handled_by === "ai" ? "AI agent" : "Human"} /></Field>
              <Field label="From">{c.caller_name ? `${c.caller_name} (${c.caller_number})` : c.caller_number}</Field>
              <Field label="To">{c.callee_name ? `${c.callee_name} (${c.callee_number})` : c.callee_number}</Field>
              <Field label="Answered by">{c.answered_by?.full_name}</Field>
              <Field label="Placed by">{c.initiated_by?.full_name}</Field>
              <Field label="Duration">{formatDuration(c.duration_seconds)}</Field>
              <Field label="Gateway / trunk">{c.trunk}</Field>
              <Field label="Answered">{c.answered_at && formatDateTime(c.answered_at)}</Field>
              <Field label="Ended">{c.ended_at && formatDateTime(c.ended_at)}</Field>
              {c.hangup_cause && <Field label="Hangup cause">{c.hangup_cause}</Field>}
              {c.agent_state && <Field label="Agent state">{c.agent_state}</Field>}
            </dl>
            {c.has_recording && can("calls:recordings") && (
              <div className="space-y-2">
                <Separator />
                <p className="text-sm font-medium">Recording</p>
                {audioUrl ? (
                  <audio controls autoPlay src={audioUrl} className="w-full" />
                ) : (
                  <Button variant="outline" size="sm" onClick={() => loadRecording.mutate()} disabled={loadRecording.isPending}>
                    {loadRecording.isPending ? <Loader2 className="animate-spin" /> : <PlayCircle />} Load recording
                  </Button>
                )}
              </div>
            )}
            <Separator />
            <div className="space-y-2">
              <p className="text-sm font-medium">Transcript</p>
              <Transcript segments={c.transcript} empty="No transcript. Transcripts appear when an AI agent or the transcription pipeline handles the call." />
            </div>
            <Separator />
            <NotesEditor key={c.notes ?? ""} callId={c.id} initial={c.notes ?? ""} />
          </div>
        )}
    </>
  );
}
