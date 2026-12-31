"use client";

import { useQuery } from "@tanstack/react-query";
import { Headphones } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { useAuth } from "@/components/providers/auth-provider";
import {
  Sidebar, SidebarContent, SidebarFooter, SidebarGroup, SidebarGroupContent,
  SidebarGroupLabel, SidebarHeader, SidebarMenu, SidebarMenuBadge, SidebarMenuButton,
  SidebarMenuItem, SidebarMenuSkeleton, SidebarRail,
} from "@/components/ui/sidebar";
import { APP_NAME } from "@/lib/config";
import { NAVIGATION } from "@/lib/navigation";
import { dashboardService } from "@/services/misc";

export function AppSidebar() {
  const pathname = usePathname();
  const { can, status } = useAuth();
  const { data: summary } = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: () => dashboardService.summary(),
    enabled: can("dashboard:read"),
    refetchInterval: 60_000,
  });
  const badges = {
    chats_waiting: summary?.chats_waiting ?? 0,
    calls_active: (summary?.calls_active ?? 0) + (summary?.calls_ringing ?? 0),
  };

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg" render={<Link href="/dashboard" />}>
              <div className="flex aspect-square size-8 items-center justify-center rounded-lg bg-sidebar-primary text-sidebar-primary-foreground">
                <Headphones className="size-4" />
              </div>
              <div className="grid flex-1 text-left leading-tight">
                <span className="truncate font-semibold">{APP_NAME}</span>
                <span className="truncate text-xs text-muted-foreground">Admissions & Front Desk</span>
              </div>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        {status === "loading" && (
          <SidebarGroup>
            <SidebarMenu>
              {Array.from({ length: 7 }, (_, i) => (
                <SidebarMenuItem key={i}>
                  <SidebarMenuSkeleton showIcon width={`${55 + ((i * 17) % 35)}%`} />
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroup>
        )}
        {NAVIGATION.map((group) => {
          const items = group.items.filter((item) => !item.permission || can(item.permission));
          if (!items.length) return null;
          return (
            <SidebarGroup key={group.label}>
              <SidebarGroupLabel>{group.label}</SidebarGroupLabel>
              <SidebarGroupContent>
                <SidebarMenu>
                  {items.map((item) => {
                    const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
                    const badge = item.badge ? badges[item.badge] : 0;
                    return (
                      <SidebarMenuItem key={item.href}>
                        <SidebarMenuButton isActive={active} tooltip={item.title} render={<Link href={item.href} />}>
                          <item.icon />
                          <span>{item.title}</span>
                        </SidebarMenuButton>
                        {badge > 0 && <SidebarMenuBadge>{badge}</SidebarMenuBadge>}
                      </SidebarMenuItem>
                    );
                  })}
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>
          );
        })}
      </SidebarContent>
      <SidebarFooter>
        <p className="px-2 text-[11px] text-muted-foreground group-data-[collapsible=icon]:hidden">
          AI agent integration: coming next phase
        </p>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}
