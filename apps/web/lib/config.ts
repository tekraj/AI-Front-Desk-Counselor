/**
 * Browser-side configuration.
 *
 * NEXT_PUBLIC_* values are inlined at build time. In production the web app,
 * API, Centrifugo and the SIP WebSocket share one origin behind the reverse
 * proxy, so API_URL is empty (relative URLs) and the same image works in any
 * environment. Realtime and SIP URLs are delivered by the API at runtime.
 */
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");
export const API_PREFIX = `${API_URL}/api/v1`;
export const APP_NAME = "FrontDesk";

/** Convert an http(s) URL (or relative path) into a ws(s) URL. */
export function toWebSocketUrl(path: string): string {
  const base = API_URL || window.location.origin;
  const url = new URL(path, base);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}
