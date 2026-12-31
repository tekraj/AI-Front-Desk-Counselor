"use client";

import { Centrifuge, type Subscription } from "centrifuge";
import { Loader2, MessageCircle, Send, X } from "lucide-react";
import { use, useCallback, useEffect, useRef, useState } from "react";
import { browser } from "react-dom";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { API_PREFIX } from "@/lib/config";
import type { ChatMessage, RealtimeEvent } from "@/lib/types";
import { cn } from "@/lib/utils";

interface Stored {
  sessionId: string;
  token: string;
}
interface RealtimeCreds {
  url: string;
  token: string;
  channel: string;
  subscription_token: string;
}

const STORAGE_KEY = "fd-chat-session";

async function call<T>(path: string, init: RequestInit & { visitorToken?: string } = {}): Promise<T> {
  const res = await fetch(`${API_PREFIX}/public/chat${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init.visitorToken ? { "X-Visitor-Token": init.visitorToken } : {}),
    },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw Object.assign(new Error(body?.error?.message ?? "Chat is unavailable right now"), { status: res.status });
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

function toWs(url: string) {
  const u = new URL(url, window.location.origin);
  if (u.protocol.startsWith("http")) u.protocol = u.protocol === "https:" ? "wss:" : "ws:";
  return u.toString();
}

/**
 * Visitor-facing chat, rendered inside an iframe by public/widget.js.
 * Visitors are anonymous: the API issues a per-session visitor token and a
 * realtime token restricted to that session's channel.
 */
export function ChatWidget() {
  use(browser("The widget keeps its session in localStorage."));
  const params = new URLSearchParams(window.location.search);
  const site = params.get("site") ?? (document.referrer ? new URL(document.referrer).hostname : undefined);
  const pageUrl = params.get("page") ?? undefined;
  const embedded = window.parent !== window;

  const [stored, setStored] = useState<Stored | null>(() => {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null");
    } catch {
      return null;
    }
  });
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [closed, setClosed] = useState(false);
  const [draft, setDraft] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const addMessage = useCallback((m: ChatMessage) => {
    setMessages((cur) => (cur.some((x) => x.id === m.id) ? cur : [...cur, m]));
  }, []);

  const reset = useCallback(() => {
    localStorage.removeItem(STORAGE_KEY);
    setStored(null);
    setMessages([]);
    setClosed(false);
  }, []);

  // Load history and connect realtime for an existing session.
  useEffect(() => {
    if (!stored) return;
    let centrifuge: Centrifuge | null = null;
    let sub: Subscription | null = null;
    let cancelled = false;
    (async () => {
      try {
        const history = await call<ChatMessage[]>(`/sessions/${stored.sessionId}/messages`, { visitorToken: stored.token });
        if (cancelled) return;
        setMessages(history);
        const creds = await call<RealtimeCreds>(`/sessions/${stored.sessionId}/realtime-token`, {
          method: "POST",
          visitorToken: stored.token,
        });
        if (cancelled) return;
        const refresh = () =>
          call<RealtimeCreds>(`/sessions/${stored.sessionId}/realtime-token`, { method: "POST", visitorToken: stored.token });
        centrifuge = new Centrifuge(toWs(creds.url), {
          token: creds.token,
          getToken: async () => (await refresh()).token,
        });
        sub = centrifuge.newSubscription(creds.channel, {
          token: creds.subscription_token,
          getToken: async () => (await refresh()).subscription_token,
        });
        sub.on("publication", (ctx) => {
          const event = ctx.data as RealtimeEvent<ChatMessage & { status?: string }>;
          if (event.type === "chat.message.created") addMessage(event.data);
          if (event.type === "chat.session.status" && event.data.status === "closed") setClosed(true);
        });
        sub.subscribe();
        centrifuge.connect();
      } catch (err) {
        const status = (err as { status?: number }).status;
        if (status === 404 || status === 403) reset();
        else setError((err as Error).message);
      }
    })();
    return () => {
      cancelled = true;
      sub?.unsubscribe();
      centrifuge?.disconnect();
    };
  }, [stored, addMessage, reset]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  async function start(e: React.FormEvent) {
    e.preventDefault();
    if (!draft.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await call<{ session_id: string; visitor_token: string }>("/sessions", {
        method: "POST",
        body: JSON.stringify({
          visitor_name: name.trim() || null,
          visitor_email: email.trim() || null,
          site,
          page_url: pageUrl,
          initial_message: draft.trim(),
        }),
      });
      const s = { sessionId: res.session_id, token: res.visitor_token };
      localStorage.setItem(STORAGE_KEY, JSON.stringify(s));
      setDraft("");
      setStored(s);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function send(e?: React.FormEvent) {
    e?.preventDefault();
    if (!stored || !draft.trim()) return;
    setBusy(true);
    try {
      const msg = await call<ChatMessage>(`/sessions/${stored.sessionId}/messages`, {
        method: "POST",
        visitorToken: stored.token,
        body: JSON.stringify({ content: draft.trim() }),
      });
      addMessage(msg);
      setDraft("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function endChat() {
    if (stored) await call(`/sessions/${stored.sessionId}/close`, { method: "POST", visitorToken: stored.token }).catch(() => undefined);
    reset();
  }

  return (
    <div className="flex h-svh flex-col bg-background text-foreground">
      <header className="flex items-center gap-3 bg-primary px-4 py-3 text-primary-foreground">
        <MessageCircle className="size-5" />
        <div className="flex-1">
          <p className="text-sm font-semibold">Admissions help desk</p>
          <p className="text-xs opacity-80">We usually reply within a few minutes</p>
        </div>
        {stored && !closed && (
          <Button size="xs" variant="secondary" onClick={endChat}>End chat</Button>
        )}
        {embedded && (
          <button aria-label="Close chat" className="rounded p-1 hover:bg-white/10" onClick={() => window.parent.postMessage({ type: "fd-chat:close" }, "*")}>
            <X className="size-4" />
          </button>
        )}
      </header>

      {!stored ? (
        <form onSubmit={start} className="flex flex-1 flex-col gap-3 overflow-y-auto p-4">
          <p className="text-sm text-muted-foreground">
            Ask about programmes, eligibility, fees or the admission process. Leave your details if you&apos;d like us to follow up.
          </p>
          <Input placeholder="Your name (optional)" value={name} onChange={(e) => setName(e.target.value)} maxLength={200} />
          <Input type="email" placeholder="Email (optional)" value={email} onChange={(e) => setEmail(e.target.value)} />
          <Textarea rows={4} placeholder="How can we help?" value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={4000} required />
          {error && <p className="text-xs text-destructive">{error}</p>}
          <Button type="submit" disabled={busy || !draft.trim()}>
            {busy && <Loader2 className="animate-spin" />} Start chat
          </Button>
          <p className="mt-auto text-center text-[11px] text-muted-foreground">Conversations may be recorded to improve our service.</p>
        </form>
      ) : (
        <>
          <div className="flex-1 space-y-2 overflow-y-auto p-4">
            {messages.map((m) =>
              m.sender_type === "system" ? (
                <p key={m.id} className="text-center text-xs text-muted-foreground">{m.content}</p>
              ) : (
                <div key={m.id} className={cn("flex flex-col", m.sender_type === "visitor" ? "items-end" : "items-start")}>
                  <div
                    className={cn(
                      "max-w-[85%] rounded-2xl px-3 py-2 text-sm whitespace-pre-wrap",
                      m.sender_type === "visitor" ? "rounded-br-sm bg-primary text-primary-foreground" : "rounded-bl-sm bg-muted",
                    )}
                  >
                    {m.content}
                  </div>
                  {m.sender_type !== "visitor" && (
                    <span className="mt-0.5 text-[10px] text-muted-foreground">{m.sender_name ?? (m.sender_type === "agent" ? "Assistant" : "Staff")}</span>
                  )}
                </div>
              ),
            )}
            <div ref={bottom} />
          </div>
          {error && <p className="px-4 text-xs text-destructive">{error}</p>}
          {closed ? (
            <div className="space-y-2 border-t p-3 text-center">
              <p className="text-sm text-muted-foreground">This conversation has ended.</p>
              <Button size="sm" variant="outline" onClick={reset}>Start a new chat</Button>
            </div>
          ) : (
            <form onSubmit={send} className="flex items-end gap-2 border-t p-3">
              <Textarea
                rows={1}
                className="max-h-32 min-h-10 resize-none"
                placeholder="Type a message…"
                value={draft}
                maxLength={4000}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void send();
                  }
                }}
              />
              <Button type="submit" size="icon" aria-label="Send" disabled={busy || !draft.trim()}>
                {busy ? <Loader2 className="animate-spin" /> : <Send />}
              </Button>
            </form>
          )}
        </>
      )}
    </div>
  );
}
