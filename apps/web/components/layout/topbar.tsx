"use client";

import { LogOut, Moon, Phone, PhoneOff, Radio, Sun, UserCog } from "lucide-react";
import Link from "next/link";
import { useTheme } from "next-themes";

import { useAuth } from "@/components/providers/auth-provider";
import { useRealtime } from "@/components/providers/realtime-provider";
import { useSoftphone } from "@/components/providers/softphone-provider";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Separator } from "@/components/ui/separator";
import { SidebarTrigger } from "@/components/ui/sidebar";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { initials, titleCase } from "@/lib/format";
import { cn } from "@/lib/utils";

function Indicator({ ok, warn, label, icon: Icon }: { ok: boolean; warn?: boolean; label: string; icon: typeof Radio }) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <div className="flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs text-muted-foreground" />
        }
      >
        <span className={cn("size-2 rounded-full", ok ? "bg-emerald-500" : warn ? "bg-amber-500" : "bg-red-500")} />
        <Icon className="size-3.5" />
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  );
}

export function Topbar() {
  const { user, logout, can } = useAuth();
  const { state } = useRealtime();
  const softphone = useSoftphone();
  const { resolvedTheme, setTheme } = useTheme();

  return (
    <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2 border-b bg-background/80 px-4 backdrop-blur">
      <SidebarTrigger className="-ml-1" />
      <Separator orientation="vertical" className="mr-2 h-4" />
      <div className="flex-1" />
      <Indicator
        ok={state === "connected"}
        warn={state === "connecting"}
        icon={Radio}
        label={`Real-time updates: ${state}`}
      />
      {can("calls:make") && (
        <Indicator
          ok={softphone.registration === "registered"}
          warn={softphone.registration === "connecting" || softphone.registration === "unregistered"}
          icon={softphone.registration === "registered" ? Phone : PhoneOff}
          label={
            softphone.registration === "registered"
              ? `Softphone ready (ext. ${softphone.credentials?.extension})`
              : `Softphone ${softphone.registration}${softphone.error ? `: ${softphone.error}` : ""}`
          }
        />
      )}
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="Toggle theme"
        onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
      >
        <Sun className="hidden dark:block" />
        <Moon className="dark:hidden" />
      </Button>
      <DropdownMenu>
        <DropdownMenuTrigger render={<Button variant="ghost" className="h-9 gap-2 px-1.5" />}>
          <Avatar className="size-7">
            <AvatarFallback className="text-xs">{initials(user?.full_name)}</AvatarFallback>
          </Avatar>
          <span className="hidden text-sm font-medium md:inline">{user?.full_name}</span>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-56">
          <DropdownMenuGroup>
            <DropdownMenuLabel>
              <div className="truncate font-medium text-foreground">{user?.full_name}</div>
              <div className="truncate text-xs font-normal">{user?.email}</div>
              <div className="mt-1 text-xs font-normal">{user && titleCase(user.role)}</div>
            </DropdownMenuLabel>
          </DropdownMenuGroup>
          <DropdownMenuSeparator />
          <DropdownMenuItem render={<Link href="/account" />}>
            <UserCog /> My account
          </DropdownMenuItem>
          <DropdownMenuItem variant="destructive" onClick={() => logout()}>
            <LogOut /> Sign out
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </header>
  );
}
