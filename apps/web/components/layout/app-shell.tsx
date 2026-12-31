"use client";

import { Loader2 } from "lucide-react";
import type { ReactNode } from "react";

import { ActiveCallBar, IncomingCallDialog, LiveNotifications } from "@/components/layout/call-overlays";
import { AppSidebar } from "@/components/layout/app-sidebar";
import { Topbar } from "@/components/layout/topbar";
import { AuthProvider } from "@/components/providers/auth-provider";
import { RealtimeProvider } from "@/components/providers/realtime-provider";
import { SoftphoneProvider } from "@/components/providers/softphone-provider";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";

export function FullPageLoader({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex min-h-svh items-center justify-center gap-2 text-sm text-muted-foreground">
      <Loader2 className="size-4 animate-spin" /> {label}
    </div>
  );
}

/**
 * Authenticated application shell.
 *
 * It prerenders (navigation chrome + page skeletons) so navigations are
 * instant; the session is restored in the browser from the httpOnly refresh
 * cookie, and API calls wait for that before firing. Anonymous visitors are
 * redirected to /login by the AuthProvider. Data is only ever fetched with a
 * valid access token, so nothing sensitive is in the prerendered HTML.
 */
export function AppShell({ children }: { children: ReactNode }) {
  return (
    <AuthProvider>
      <RealtimeProvider>
        <SoftphoneProvider>
          <SidebarProvider>
            <AppSidebar />
            <SidebarInset>
              <Topbar />
              <main className="flex-1 p-4 md:p-6 lg:p-8">{children}</main>
            </SidebarInset>
          </SidebarProvider>
          <IncomingCallDialog />
          <ActiveCallBar />
          <LiveNotifications />
        </SoftphoneProvider>
      </RealtimeProvider>
    </AuthProvider>
  );
}
