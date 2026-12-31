import {
  Activity, AudioLines, BookOpenText, Headset, History, LayoutDashboard,
  MessagesSquare, PhoneCall, ServerCog, UserCog, Users,
  type LucideIcon,
} from "lucide-react";

import type { Permission } from "@/lib/types";

export interface NavItem {
  title: string;
  href: string;
  icon: LucideIcon;
  permission?: Permission;
  badge?: "chats_waiting" | "calls_active";
}

export interface NavGroup {
  label: string;
  items: NavItem[];
}

export const NAVIGATION: NavGroup[] = [
  {
    label: "Overview",
    items: [{ title: "Dashboard", href: "/dashboard", icon: LayoutDashboard, permission: "dashboard:read" }],
  },
  {
    label: "Operations",
    items: [
      { title: "Live Chat", href: "/chat", icon: MessagesSquare, permission: "chat:read", badge: "chats_waiting" },
      { title: "FrontDesk", href: "/frontdesk", icon: PhoneCall, permission: "calls:make" },
      { title: "Call History", href: "/calls", icon: History, permission: "calls:read" },
      { title: "Live Monitoring", href: "/monitoring", icon: Activity, permission: "calls:monitor", badge: "calls_active" },
    ],
  },
  {
    label: "Knowledge & Voice",
    items: [
      { title: "Documents", href: "/documents", icon: BookOpenText, permission: "documents:read" },
      { title: "Speech Lab", href: "/speech", icon: AudioLines, permission: "speech:use" },
    ],
  },
  {
    label: "Administration",
    items: [
      { title: "Users & Roles", href: "/users", icon: Users, permission: "users:read" },
      { title: "Telephony Devices", href: "/devices", icon: Headset, permission: "devices:read" },
      { title: "System Status", href: "/system", icon: ServerCog, permission: "system:read" },
      { title: "My Account", href: "/account", icon: UserCog },
    ],
  },
];
