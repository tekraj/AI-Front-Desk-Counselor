"use client";

import { useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import {
  createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState, useSyncExternalStore,
} from "react";

import { markSessionReady, refreshSession, setSessionExpiredHandler, tokenStore } from "@/lib/api";
import type { CurrentUser, Permission } from "@/lib/types";
import { authService } from "@/services/auth";

type Status = "loading" | "authenticated" | "anonymous";

interface AuthContextValue {
  user: CurrentUser | null;
  status: Status;
  can: (permission: Permission) => boolean;
  login: (email: string, password: string) => Promise<CurrentUser>;
  logout: () => Promise<void>;
  reload: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [restoring, setRestoring] = useState(true);
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();
  // The access token lives in a module-level store (set by login, refresh and
  // logout). Deriving status from it keeps this provider correct even when its
  // state is preserved across navigations (e.g. /login -> /dashboard).
  const token = useSyncExternalStore(tokenStore.subscribe, tokenStore.get, () => null);
  const status: Status = restoring ? "loading" : token ? (user ? "authenticated" : "loading") : "anonymous";

  // Restore the session from the httpOnly refresh cookie on first load.
  useEffect(() => {
    let cancelled = false;
    refreshSession().then((data) => {
      markSessionReady();
      if (cancelled) return;
      setUser(data?.user ?? null);
      setRestoring(false);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // A token appeared without a loaded profile (signed in on /login): load it.
  useEffect(() => {
    if (restoring || !token || user) return;
    let cancelled = false;
    authService
      .me()
      .then((me) => !cancelled && setUser(me))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [restoring, token, user]);

  useEffect(() => {
    setSessionExpiredHandler(() => {
      tokenStore.set(null);
      setUser(null);
      queryClient.clear();
      const next = encodeURIComponent(window.location.pathname);
      router.replace(`/login?next=${next}&expired=1`);
    });
    return () => setSessionExpiredHandler(null);
  }, [router, queryClient]);

  // Redirect anonymous users away from protected routes.
  useEffect(() => {
    if (status === "anonymous" && pathname !== "/login") {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [status, pathname, router]);

  const login = useCallback(async (email: string, password: string) => {
    const data = await authService.login(email, password);
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    await authService.logout().catch(() => undefined);
    setUser(null);
    queryClient.clear();
    router.replace("/login");
  }, [queryClient, router]);

  const reload = useCallback(async () => {
    setUser(await authService.me());
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      status,
      can: (permission) => !!user?.permissions.includes(permission),
      login,
      logout,
      reload,
    }),
    [user, status, login, logout, reload],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
