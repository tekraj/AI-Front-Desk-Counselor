"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { AudioLines, Cpu, Cloud, FileAudio, Loader2, Mic, Radio, Square, Volume2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/common/page-header";
import { SimpleSelect } from "@/components/common/simple-select";
import { StatusBadge } from "@/components/common/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage, tokenStore } from "@/lib/api";
import { API_PREFIX, toWebSocketUrl } from "@/lib/config";
import { startMicPcm, type MicStream } from "@/lib/mic-pcm";
import type { CurrentUser, SpeechProviders, STTResult } from "@/lib/types";
import { speechService } from "@/services/misc";

const LANGUAGES = [
  { value: "en", label: "English" },
  { value: "ne", label: "Nepali (external providers)" },
];

export function SpeechView() {
  const providers = useQuery({ queryKey: ["speech", "providers"], queryFn: () => speechService.providers() });
  return (
    <div className="space-y-6">
      <PageHeader
        title="Speech Lab"
        description="Try the text-to-speech and speech-to-text engines the voice agents will use. Local CPU models are the default."
      />
      <Tabs defaultValue="tts">
        <TabsList>
          <TabsTrigger value="tts"><Volume2 /> Text to speech</TabsTrigger>
          <TabsTrigger value="stt"><FileAudio /> Transcribe audio</TabsTrigger>
          <TabsTrigger value="live"><Radio /> Live transcription</TabsTrigger>
          <TabsTrigger value="providers"><Cpu /> Providers</TabsTrigger>
        </TabsList>
        <TabsContent value="tts" className="mt-4"><TtsPanel providers={providers.data} /></TabsContent>
        <TabsContent value="stt" className="mt-4"><SttPanel providers={providers.data} /></TabsContent>
        <TabsContent value="live" className="mt-4"><LivePanel providers={providers.data} /></TabsContent>
        <TabsContent value="providers" className="mt-4">
          {providers.data ? <ProvidersTable data={providers.data} /> : <Skeleton className="h-64" />}
        </TabsContent>
      </Tabs>
    </div>
  );
}

function providerOptions(list: SpeechProviders["tts"] | undefined) {
  return (list ?? []).filter((p) => p.available).map((p) => ({ value: p.name, label: `${p.name}${p.local ? " (local)" : ""}` }));
}

function TtsPanel({ providers }: { providers?: SpeechProviders }) {
  const [text, setText] = useState("Namaste! Welcome to the admissions office. How can I help you today?");
  const [provider, setProvider] = useState("");
  const [voice, setVoice] = useState("");
  const [language, setLanguage] = useState("en");
  const [result, setResult] = useState<{ url: string; provider: string | null; voice: string | null; ms: number } | null>(null);

  const selected = providers?.tts.find((p) => p.name === (provider || providers.default_tts));
  useEffect(() => () => { if (result) URL.revokeObjectURL(result.url); }, [result]);

  const synth = useMutation({
    mutationFn: async () => {
      const t0 = performance.now();
      const out = await speechService.tts({ text, provider: provider || undefined, voice: voice || undefined, language });
      return { url: URL.createObjectURL(out.blob), provider: out.provider, voice: out.voice, ms: performance.now() - t0 };
    },
    onSuccess: setResult,
    onError: (err) => toast.error(errorMessage(err)),
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Text to speech</CardTitle>
        <CardDescription>The first request may take a few seconds while the local model loads.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <Textarea rows={4} maxLength={5000} value={text} onChange={(e) => setText(e.target.value)} />
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="grid gap-1.5">
            <Label>Provider</Label>
            <SimpleSelect value={provider} onChange={(v) => { setProvider(v); setVoice(""); }} allLabel={`Default (${providers?.default_tts ?? "…"})`} options={providerOptions(providers?.tts)} />
          </div>
          <div className="grid gap-1.5">
            <Label>Voice</Label>
            <SimpleSelect value={voice} onChange={setVoice} allLabel="Default voice" options={(selected?.voices ?? []).map((v) => ({ value: v, label: v }))} />
          </div>
          <div className="grid gap-1.5">
            <Label>Language</Label>
            <SimpleSelect value={language} onChange={setLanguage} options={LANGUAGES} />
          </div>
        </div>
        <Button onClick={() => synth.mutate()} disabled={!text.trim() || synth.isPending}>
          {synth.isPending ? <Loader2 className="animate-spin" /> : <Volume2 />} Synthesize
        </Button>
        {result && (
          <div className="space-y-2 rounded-md border p-3">
            <audio controls autoPlay src={result.url} className="w-full" />
            <p className="text-xs text-muted-foreground">
              {result.provider} · {result.voice} · {Math.round(result.ms)} ms round trip
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function SttPanel({ providers }: { providers?: SpeechProviders }) {
  const [provider, setProvider] = useState("");
  const [language, setLanguage] = useState("en");
  const [recording, setRecording] = useState(false);
  const [result, setResult] = useState<(STTResult & { ms: number }) | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const transcribe = useMutation({
    mutationFn: async ({ blob, name }: { blob: Blob; name: string }) => {
      const t0 = performance.now();
      const res = await speechService.stt(blob, name, language, provider || undefined);
      return { ...res, ms: performance.now() - t0 };
    },
    onSuccess: setResult,
    onError: (err) => toast.error(errorMessage(err)),
  });

  async function toggleRecord() {
    if (recording) {
      recorder.current?.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        setRecording(false);
        const blob = new Blob(chunks, { type: rec.mimeType });
        transcribe.mutate({ blob, name: `recording.${rec.mimeType.includes("ogg") ? "ogg" : "webm"}` });
      };
      rec.start();
      recorder.current = rec;
      setRecording(true);
    } catch (err) {
      toast.error(`Microphone unavailable: ${errorMessage(err)}`);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Transcribe audio</CardTitle>
        <CardDescription>Upload a file (WAV, MP3, OGG, WebM, M4A) or record a short clip.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="grid gap-1.5">
            <Label>Provider</Label>
            <SimpleSelect value={provider} onChange={setProvider} allLabel={`Default (${providers?.default_stt ?? "…"})`} options={providerOptions(providers?.stt)} />
          </div>
          <div className="grid gap-1.5">
            <Label>Language</Label>
            <SimpleSelect value={language} onChange={setLanguage} options={LANGUAGES} />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => fileRef.current?.click()} disabled={transcribe.isPending || recording}>
            <FileAudio /> Choose file
          </Button>
          <Button variant={recording ? "destructive" : "outline"} onClick={toggleRecord} disabled={transcribe.isPending}>
            {recording ? <><Square /> Stop & transcribe</> : <><Mic /> Record</>}
          </Button>
          {transcribe.isPending && <span className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" /> Transcribing…</span>}
        </div>
        <input
          ref={fileRef}
          type="file"
          accept="audio/*,.wav,.mp3,.ogg,.webm,.m4a,.flac"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) transcribe.mutate({ blob: f, name: f.name });
            e.target.value = "";
          }}
        />
        {result && (
          <div className="space-y-2 rounded-md border p-4">
            <p className="text-sm leading-relaxed">{result.text || <em className="text-muted-foreground">No speech detected.</em>}</p>
            <p className="text-xs text-muted-foreground">
              {result.provider} · language {result.language ?? "?"} · {result.duration?.toFixed(1) ?? "?"}s audio · {Math.round(result.ms)} ms
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function LivePanel({ providers }: { providers?: SpeechProviders }) {
  const [language, setLanguage] = useState("en");
  const [provider, setProvider] = useState("");
  const [state, setState] = useState<"idle" | "connecting" | "live" | "stopping">("idle");
  const [finals, setFinals] = useState<string[]>([]);
  const [partial, setPartial] = useState("");
  const [level, setLevel] = useState(0);
  const ws = useRef<WebSocket | null>(null);
  const mic = useRef<MicStream | null>(null);

  const cleanup = () => {
    mic.current?.stop();
    mic.current = null;
    ws.current?.close();
    ws.current = null;
    setLevel(0);
    setState("idle");
  };
  useEffect(() => cleanup, []);

  async function start() {
    setState("connecting");
    setFinals([]);
    setPartial("");
    try {
      await api.get<CurrentUser>("/auth/me"); // refreshes the access token if it expired
      const params = new URLSearchParams({ token: tokenStore.get() ?? "", language });
      if (provider) params.set("provider", provider);
      const socket = new WebSocket(toWebSocketUrl(`${API_PREFIX}/speech/stt/stream?${params}`));
      socket.binaryType = "arraybuffer";
      ws.current = socket;
      socket.onmessage = async (e) => {
        const msg = JSON.parse(e.data as string) as { type: string; text?: string; message?: string };
        if (msg.type === "ready") {
          try {
            mic.current = await startMicPcm((pcm, peak) => {
              setLevel(peak);
              if (socket.readyState === WebSocket.OPEN) socket.send(pcm);
            });
            setState("live");
          } catch (err) {
            toast.error(`Microphone unavailable: ${errorMessage(err)}`);
            cleanup();
          }
        } else if (msg.type === "partial") setPartial(msg.text ?? "");
        else if (msg.type === "final") {
          setPartial("");
          if (msg.text) setFinals((f) => [...f, msg.text!]);
        } else if (msg.type === "error") toast.error(msg.message ?? "Transcription error");
        else if (msg.type === "stopped") cleanup();
      };
      socket.onclose = (e) => {
        if (e.code === 4401 || e.code === 4403) toast.error("Not authorised for live transcription");
        cleanup();
      };
    } catch (err) {
      toast.error(errorMessage(err));
      cleanup();
    }
  }

  function stop() {
    setState("stopping");
    mic.current?.stop();
    mic.current = null;
    ws.current?.send(JSON.stringify({ type: "stop" }));
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Live transcription</CardTitle>
        <CardDescription>
          Streams 16 kHz audio from your microphone to the gateway, the same pipeline that live call transcription will use.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="grid gap-1.5">
            <Label>Provider</Label>
            <SimpleSelect value={provider} onChange={setProvider} allLabel="Default" options={providerOptions(providers?.stt)} disabled={state !== "idle"} />
          </div>
          <div className="grid gap-1.5">
            <Label>Language</Label>
            <SimpleSelect value={language} onChange={setLanguage} options={LANGUAGES} disabled={state !== "idle"} />
          </div>
          {state === "idle" ? (
            <Button onClick={start}><Mic /> Start</Button>
          ) : (
            <Button variant="destructive" onClick={stop} disabled={state !== "live"}>
              {state === "live" ? <Square /> : <Loader2 className="animate-spin" />}
              {state === "connecting" ? "Connecting…" : state === "stopping" ? "Finishing…" : "Stop"}
            </Button>
          )}
        </div>
        {state === "live" && (
          <div className="flex items-center gap-2">
            <AudioLines className="size-4 text-emerald-600" />
            <Progress value={Math.min(100, level * 140)} className="h-1.5 max-w-xs" />
          </div>
        )}
        <div className="min-h-32 space-y-1 rounded-md border p-4 text-sm leading-relaxed">
          {finals.map((t, i) => <p key={i}>{t}</p>)}
          {partial && <p className="text-muted-foreground italic">{partial}…</p>}
          {!finals.length && !partial && <p className="text-muted-foreground">Transcript appears here as you speak.</p>}
        </div>
      </CardContent>
    </Card>
  );
}

function ProvidersTable({ data }: { data: SpeechProviders }) {
  const rows = [...data.stt, ...data.tts];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Speech providers</CardTitle>
        <CardDescription>
          Local engines run on CPU inside the speech service and need no API keys. External providers are optional and enabled by
          setting their API key in the environment.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Provider</TableHead>
              <TableHead>Kind</TableHead>
              <TableHead>Runs</TableHead>
              <TableHead>Languages</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((p) => (
              <TableRow key={`${p.kind}-${p.name}`}>
                <TableCell className="font-medium">
                  {p.name}
                  {(p.name === data.default_stt && p.kind === "stt") || (p.name === data.default_tts && p.kind === "tts") ? (
                    <Badge variant="secondary" className="ml-2">default</Badge>
                  ) : null}
                </TableCell>
                <TableCell className="uppercase">{p.kind}</TableCell>
                <TableCell>
                  <span className="inline-flex items-center gap-1 text-sm">
                    {p.local ? <><Cpu className="size-3.5" /> Local CPU</> : <><Cloud className="size-3.5" /> External API</>}
                  </span>
                </TableCell>
                <TableCell className="max-w-48 truncate text-sm">{p.languages.join(", ") || "-"}</TableCell>
                <TableCell>
                  <StatusBadge status={p.available ? "up" : "disabled"} label={p.available ? (p.loaded ? "Loaded" : "Available") : "Not configured"} />
                  {p.detail && <p className="mt-1 text-xs text-muted-foreground">{p.detail}</p>}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}
