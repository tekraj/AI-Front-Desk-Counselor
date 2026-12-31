"use client";

/**
 * Centrifugo client shared by the whole app.
 *
 * Connection and subscription tokens come from the API gateway, which
 * enforces RBAC per channel. Several components may listen to the same
 * channel; a single Centrifugo subscription is shared via a listener registry.
 */
import { Centrifuge, type PublicationContext, type Subscription } from "centrifuge";
import { createContext, type ReactNode, useContext, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import type { RealtimeEvent } from "@/lib/types";
import { realtimeService } from "@/services/misc";

type Handler = (event: RealtimeEvent) => void;
type ConnectionState = "disconnected" | "connecting" | "connected";

interface RealtimeContextValue {
  state: ConnectionState;
  subscribe: (channel: string, handler: Handler) => () => void;
}

const RealtimeContext = createContext<RealtimeContextValue | null>(null);

export function RealtimeProvider({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const [state, setState] = useState<ConnectionState>("disconnected");
  const clientRef = useRef<Centrifuge | null>(null);
  const listeners = useRef(new Map<string, Set<Handler>>());
  const subs = useRef(new Map<string, Subscription>());

  const ensureSubscription = (client: Centrifuge, channel: string) => {
    if (subs.current.has(channel)) return;
    const sub =
      client.getSubscription(channel) ??
      client.newSubscription(channel, {
        getToken: async () => (await realtimeService.subscriptionToken(channel)).token,
      });
    sub.on("publication", (ctx: PublicationContext) => {
      listeners.current.get(channel)?.forEach((h) => h(ctx.data as RealtimeEvent));
    });
    sub.subscribe();
    subs.current.set(channel, sub);
  };

  useEffect(() => {
    if (status !== "authenticated") return;
    let disposed = false;
    let client: Centrifuge | null = null;

    (async () => {
      try {
        const first = await realtimeService.token();
        if (disposed) return;
        let initialToken: string | null = first.token;
        client = new Centrifuge(first.url, {
          getToken: async () => {
            if (initialToken) {
              const t = initialToken;
              initialToken = null;
              return t;
            }
            return (await realtimeService.token()).token;
          },
        });
        client.on("connecting", () => setState("connecting"));
        client.on("connected", () => setState("connected"));
        client.on("disconnected", () => setState("disconnected"));
        clientRef.current = client;
        for (const channel of listeners.current.keys()) ensureSubscription(client, channel);
        client.connect();
      } catch {
        setState("disconnected");
      }
    })();

    const subscriptions = subs.current;
    return () => {
      disposed = true;
      subscriptions.clear();
      client?.disconnect();
      clientRef.current = null;
      setState("disconnected");
    };
  }, [status]);

  const subscribe = (channel: string, handler: Handler) => {
    let set = listeners.current.get(channel);
    if (!set) {
      set = new Set();
      listeners.current.set(channel, set);
    }
    set.add(handler);
    if (clientRef.current) ensureSubscription(clientRef.current, channel);
    return () => {
      const current = listeners.current.get(channel);
      current?.delete(handler);
      if (current && current.size === 0) {
        listeners.current.delete(channel);
        const sub = subs.current.get(channel);
        if (sub) {
          sub.unsubscribe();
          clientRef.current?.removeSubscription(sub);
          subs.current.delete(channel);
        }
      }
    };
  };

  return <RealtimeContext.Provider value={{ state, subscribe }}>{children}</RealtimeContext.Provider>;
}

export function useRealtime() {
  const ctx = useContext(RealtimeContext);
  if (!ctx) throw new Error("useRealtime must be used inside RealtimeProvider");
  return ctx;
}

/** Subscribe to a channel for the lifetime of the component. */
export function useChannel<T = unknown>(
  channel: string | null | undefined,
  handler: (event: RealtimeEvent<T>) => void,
) {
  const { subscribe } = useRealtime();
  const handlerRef = useRef(handler);
  useEffect(() => {
    handlerRef.current = handler;
  });
  useEffect(() => {
    if (!channel) return;
    return subscribe(channel, (e) => handlerRef.current(e as RealtimeEvent<T>));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [channel]);
}
