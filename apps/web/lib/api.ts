/**
 * Typed client for the FastAPI gateway.
 *
 * - The JWT access token lives in memory only (never localStorage).
 * - The refresh token is an httpOnly cookie scoped to /api/v1/auth; on a 401
 *   the client performs one silent refresh (de-duplicated across concurrent
 *   requests) and retries the original request.
 */
import { API_PREFIX } from "@/lib/config";
import type { TokenResponse } from "@/lib/types";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: unknown,
    public requestId?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Listener = (token: string | null) => void;

let accessToken: string | null = null;
let refreshPromise: Promise<TokenResponse | null> | null = null;
const listeners = new Set<Listener>();
let onSessionExpired: (() => void) | null = null;

export const tokenStore = {
  get: () => accessToken,
  set(token: string | null) {
    accessToken = token;
    listeners.forEach((l) => l(token));
  },
  subscribe(listener: Listener) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};

// Authenticated requests issued before the initial session restore (refresh
// cookie -> access token) has finished wait for it, instead of racing it with
// a burst of 401s and parallel refresh attempts.
let markReady: () => void = () => undefined;
const sessionReady = new Promise<void>((resolve) => {
  markReady = resolve;
});

export function markSessionReady() {
  markReady();
}

export function setSessionExpiredHandler(handler: (() => void) | null) {
  onSessionExpired = handler;
}

async function parseError(res: Response): Promise<ApiError> {
  let body: { error?: { code?: string; message?: string; details?: unknown; request_id?: string } } = {};
  try {
    body = await res.json();
  } catch {
    /* non-JSON error */
  }
  const err = body.error;
  return new ApiError(
    res.status,
    err?.code ?? "http_error",
    err?.message ?? (res.statusText || "Request failed"),
    err?.details,
    err?.request_id,
  );
}

export async function refreshSession(): Promise<TokenResponse | null> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const res = await fetch(`${API_PREFIX}/auth/refresh`, {
          method: "POST",
          credentials: "include",
        });
        if (!res.ok) {
          tokenStore.set(null);
          return null;
        }
        const data = (await res.json()) as TokenResponse;
        tokenStore.set(data.access_token);
        return data;
      } catch {
        return null;
      } finally {
        setTimeout(() => {
          refreshPromise = null;
        }, 0);
      }
    })();
  }
  return refreshPromise;
}

export interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  query?: Record<string, string | number | boolean | null | undefined>;
  /** Return the raw Response (for binary payloads). */
  raw?: boolean;
  auth?: boolean;
}

function buildUrl(path: string, query?: RequestOptions["query"]): string {
  const url = `${API_PREFIX}${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

export async function apiFetch<T = unknown>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, query, raw, auth = true, headers, ...init } = options;
  if (auth && !accessToken) {
    await sessionReady;
    // Still anonymous: fail locally; the AuthProvider redirects to /login.
    if (!accessToken) throw new ApiError(401, "not_authenticated", "Not signed in");
  }
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;

  const doFetch = () => {
    const h = new Headers(headers);
    if (body !== undefined && !isForm) h.set("Content-Type", "application/json");
    if (auth && accessToken) h.set("Authorization", `Bearer ${accessToken}`);
    return fetch(buildUrl(path, query), {
      ...init,
      headers: h,
      credentials: "include",
      body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body),
    });
  };

  let res = await doFetch();
  if (res.status === 401 && auth) {
    const refreshed = await refreshSession();
    if (refreshed) {
      res = await doFetch();
    } else {
      onSessionExpired?.();
    }
  }
  if (!res.ok) throw await parseError(res);
  if (raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  const type = res.headers.get("content-type") ?? "";
  return (type.includes("application/json") ? res.json() : res.text()) as Promise<T>;
}

export const api = {
  get: <T>(path: string, query?: RequestOptions["query"]) => apiFetch<T>(path, { method: "GET", query }),
  post: <T>(path: string, body?: unknown, opts: RequestOptions = {}) =>
    apiFetch<T>(path, { ...opts, method: "POST", body }),
  patch: <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: "PATCH", body }),
  delete: <T>(path: string) => apiFetch<T>(path, { method: "DELETE" }),
};

/** Upload with progress reporting (fetch has no upload progress events). */
export function uploadWithProgress<T>(
  path: string,
  form: FormData,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<T> {
  const send = (token: string | null) =>
    new Promise<{ status: number; body: string }>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", buildUrl(path));
      xhr.withCredentials = true;
      if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
      xhr.onload = () => resolve({ status: xhr.status, body: xhr.responseText });
      xhr.onerror = () => reject(new ApiError(0, "network_error", "Network error during upload"));
      xhr.onabort = () => reject(new ApiError(0, "aborted", "Upload cancelled"));
      signal?.addEventListener("abort", () => xhr.abort());
      xhr.send(form);
    });

  return (async () => {
    if (!accessToken) await sessionReady;
    if (!accessToken) throw new ApiError(401, "not_authenticated", "Not signed in");
    let result = await send(accessToken);
    if (result.status === 401 && (await refreshSession())) result = await send(accessToken);
    let parsed: unknown = null;
    try {
      parsed = JSON.parse(result.body);
    } catch {
      /* ignore */
    }
    if (result.status >= 400) {
      const err = (parsed as { error?: { code?: string; message?: string } } | null)?.error;
      throw new ApiError(result.status, err?.code ?? "upload_failed", err?.message ?? "Upload failed");
    }
    return parsed as T;
  })();
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong";
}
