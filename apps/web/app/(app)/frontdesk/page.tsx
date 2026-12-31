import type { Metadata } from "next";

import { FrontDeskView } from "@/components/telephony/frontdesk-view";

export const metadata: Metadata = { title: "FrontDesk" };

export default function FrontDeskPage() {
  return <FrontDeskView />;
}
