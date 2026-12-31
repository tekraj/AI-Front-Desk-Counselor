import type { Metadata } from "next";

import { SpeechView } from "@/components/speech/speech-view";

export const metadata: Metadata = { title: "Speech Lab" };

export default function SpeechPage() {
  return <SpeechView />;
}
