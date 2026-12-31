import type { Metadata } from "next";
import { Suspense } from "react";

import { ChatWidget } from "@/components/widget/chat-widget";

export const metadata: Metadata = { title: "Chat with admissions" };

export default function WidgetPage() {
  return (
    <Suspense fallback={<div className="h-svh bg-background" />}>
      <ChatWidget />
    </Suspense>
  );
}
