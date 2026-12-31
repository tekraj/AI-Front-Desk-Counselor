"use client";

/**
 * Browser softphone (SIP over WebSocket + WebRTC) built on SIP.js.
 *
 * Each user with calls:make gets an auto-provisioned WebRTC extension from
 * the API (/telephony/softphone). Click-to-call and supervisor monitoring are
 * originated by the API through Asterisk, which first rings this softphone;
 * those expected legs are auto-answered so the user only clicks once.
 */
import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { Session } from "sip.js";
import type { Web } from "sip.js";
import { toast } from "sonner";

import { useAuth } from "@/components/providers/auth-provider";
import { errorMessage } from "@/lib/api";
import type { SipCredentials } from "@/lib/types";
import { telephonyService } from "@/services/calls";

export type RegistrationState = "disabled" | "connecting" | "registered" | "unregistered" | "error";
export type CallState = "idle" | "incoming" | "connecting" | "active";

export interface ActiveCallInfo {
  remoteNumber: string;
  remoteName: string | null;
  direction: "incoming" | "outgoing";
  purpose: "call" | "monitor";
  startedAt: number | null;
  muted: boolean;
  held: boolean;
}

interface SoftphoneContextValue {
  registration: RegistrationState;
  error: string | null;
  credentials: SipCredentials | null;
  callState: CallState;
  call: ActiveCallInfo | null;
  answer: () => Promise<void>;
  decline: () => Promise<void>;
  hangup: () => Promise<void>;
  toggleMute: () => void;
  toggleHold: () => Promise<void>;
  sendDtmf: (tone: string) => void;
  expectCall: (purpose: "call" | "monitor", label: string) => void;
  reconnect: () => void;
}

const SoftphoneContext = createContext<SoftphoneContextValue | null>(null);

const EXPECT_WINDOW_MS = 45_000;

export function SoftphoneProvider({ children }: { children: ReactNode }) {
  const { status, can } = useAuth();
  const enabled = status === "authenticated" && can("calls:make");
  const [registration, setRegistration] = useState<RegistrationState>("disabled");
  const [error, setError] = useState<string | null>(null);
  const [credentials, setCredentials] = useState<SipCredentials | null>(null);
  const [callState, setCallState] = useState<CallState>("idle");
  const [call, setCall] = useState<ActiveCallInfo | null>(null);
  const [attempt, setAttempt] = useState(0);

  const managerRef = useRef<Web.SessionManager | null>(null);
  const sessionRef = useRef<Session | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const ringRef = useRef<{ stop: () => void } | null>(null);
  const expectedRef = useRef<{ purpose: "call" | "monitor"; label: string; until: number } | null>(null);

  const stopRing = useCallback(() => {
    ringRef.current?.stop();
    ringRef.current = null;
  }, []);

  const resetCall = useCallback(() => {
    stopRing();
    sessionRef.current = null;
    setCall(null);
    setCallState("idle");
  }, [stopRing]);

  const handleIncoming = useCallback((session: Session) => {
    const identity = session.remoteIdentity;
    const number = identity.uri.user ?? "unknown";
    const name = identity.displayName || null;
    const expected = expectedRef.current;
    const isExpected = !!expected && expected.until > Date.now();
    sessionRef.current = session;
    setCall({
      remoteNumber: number,
      remoteName: isExpected ? expected!.label : name,
      direction: isExpected ? "outgoing" : "incoming",
      purpose: isExpected ? expected!.purpose : "call",
      startedAt: null,
      muted: false,
      held: false,
    });
    if (isExpected) {
      expectedRef.current = null;
      setCallState("connecting");
      managerRef.current?.answer(session).catch((e) => {
        toast.error(`Could not connect audio: ${errorMessage(e)}`);
        resetCall();
      });
    } else {
      setCallState("incoming");
      ringRef.current = startRingtone();
    }
  }, [resetCall]);


  useEffect(() => {
    if (!enabled) return;
    let disposed = false;
    let manager: Web.SessionManager | null = null;

    (async () => {
      setRegistration("connecting");
      setError(null);
      try {
        const creds = await telephonyService.softphone();
        if (disposed) return;
        setCredentials(creds);
        if (!creds.ws_url) throw new Error("No SIP WebSocket URL configured");
        const { Web: SipWeb } = await import("sip.js");
        manager = new SipWeb.SessionManager(creds.ws_url, {
          aor: `sip:${creds.username}@${creds.domain}`,
          media: { constraints: { audio: true, video: false }, remote: { audio: audioRef.current ?? undefined } },
          maxSimultaneousSessions: 1,
          registrationRetry: true,
          registrationRetryInterval: 15,
          reconnectionAttempts: 1000,
          reconnectionDelay: 5,
          userAgentOptions: {
            authorizationUsername: creds.username,
            authorizationPassword: creds.password,
            displayName: creds.display_name,
            logBuiltinEnabled: false,
            sessionDescriptionHandlerFactoryOptions: {
              peerConnectionConfiguration: { iceServers: creds.ice_servers.map((urls) => ({ urls })) },
              iceGatheringTimeout: 3000,
            },
          },
          delegate: {
            onServerConnect: () => setRegistration("unregistered"),
            onServerDisconnect: (err) => {
              setRegistration("error");
              if (err) setError(err.message);
            },
            onRegistered: () => {
              setRegistration("registered");
              setError(null);
            },
            onUnregistered: () => setRegistration("unregistered"),
            onCallReceived: (session) => handleIncoming(session),
            onCallAnswered: () => {
              stopRing();
              setCallState("active");
              setCall((c) => (c ? { ...c, startedAt: Date.now() } : c));
            },
            onCallHangup: () => resetCall(),
            onCallHold: (_s, held) => setCall((c) => (c ? { ...c, held } : c)),
          },
        });
        managerRef.current = manager;
        await manager.connect();
        await manager.register();
      } catch (err) {
        if (!disposed) {
          setRegistration("error");
          setError(errorMessage(err));
        }
      }
    })();

    return () => {
      disposed = true;
      stopRing();
      manager?.unregister().catch(() => undefined);
      manager?.disconnect().catch(() => undefined);
      managerRef.current = null;
    };
  }, [enabled, attempt, handleIncoming, resetCall, stopRing]);

  const answer = useCallback(async () => {
    const session = sessionRef.current;
    if (!session || !managerRef.current) return;
    stopRing();
    setCallState("connecting");
    try {
      await managerRef.current.answer(session);
    } catch (e) {
      toast.error(`Could not answer: ${errorMessage(e)}`);
      resetCall();
    }
  }, [resetCall, stopRing]);

  const decline = useCallback(async () => {
    const session = sessionRef.current;
    if (session && managerRef.current) await managerRef.current.decline(session).catch(() => undefined);
    resetCall();
  }, [resetCall]);

  const hangup = useCallback(async () => {
    const session = sessionRef.current;
    if (session && managerRef.current) await managerRef.current.hangup(session).catch(() => undefined);
    resetCall();
  }, [resetCall]);

  const toggleMute = useCallback(() => {
    const session = sessionRef.current;
    const m = managerRef.current;
    if (!session || !m) return;
    if (m.isMuted(session)) m.unmute(session);
    else m.mute(session);
    setCall((c) => (c ? { ...c, muted: m.isMuted(session) } : c));
  }, []);

  const toggleHold = useCallback(async () => {
    const session = sessionRef.current;
    const m = managerRef.current;
    if (!session || !m) return;
    if (m.isHeld(session)) await m.unhold(session);
    else await m.hold(session);
  }, []);

  const sendDtmf = useCallback((tone: string) => {
    const session = sessionRef.current;
    if (session) managerRef.current?.sendDTMF(session, tone).catch(() => undefined);
  }, []);

  const expectCall = useCallback((purpose: "call" | "monitor", label: string) => {
    expectedRef.current = { purpose, label, until: Date.now() + EXPECT_WINDOW_MS };
  }, []);

  const reconnect = useCallback(() => setAttempt((a) => a + 1), []);

  return (
    <SoftphoneContext.Provider
      value={{
        registration: enabled ? registration : "disabled", error, credentials, callState, call,
        answer, decline, hangup, toggleMute, toggleHold, sendDtmf, expectCall, reconnect,
      }}
    >
      {children}
      {/* Remote party audio */}
      <audio ref={audioRef} autoPlay className="hidden" />
    </SoftphoneContext.Provider>
  );
}

export function useSoftphone() {
  const ctx = useContext(SoftphoneContext);
  if (!ctx) throw new Error("useSoftphone must be used inside SoftphoneProvider");
  return ctx;
}

/** Simple two-tone ringtone generated with WebAudio (no asset needed). */
function startRingtone(): { stop: () => void } {
  try {
    const ctx = new AudioContext();
    const gain = ctx.createGain();
    gain.gain.value = 0;
    gain.connect(ctx.destination);
    for (const freq of [440, 480]) {
      const osc = ctx.createOscillator();
      osc.frequency.value = freq;
      osc.connect(gain);
      osc.start();
    }
    let on = false;
    const timer = setInterval(() => {
      on = !on;
      gain.gain.setTargetAtTime(on ? 0.08 : 0, ctx.currentTime, 0.02);
    }, 1000);
    return {
      stop: () => {
        clearInterval(timer);
        ctx.close().catch(() => undefined);
      },
    };
  } catch {
    return { stop: () => undefined };
  }
}
