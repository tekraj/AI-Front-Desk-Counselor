import type { Metadata } from "next";

import { DevicesView } from "@/components/devices/devices-view";

export const metadata: Metadata = { title: "Telephony Devices" };

export default function Page() {
  return <DevicesView />;
}
