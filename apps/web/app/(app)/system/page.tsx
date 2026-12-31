import type { Metadata } from "next";

import { SystemView } from "@/components/system/system-view";

export const metadata: Metadata = { title: "System Status" };

export default function Page() {
  return <SystemView />;
}
