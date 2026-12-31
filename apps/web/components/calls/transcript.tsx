"use client";

import { useEffect, useRef } from "react";

import type { TranscriptSegment } from "@/lib/types";
import { cn } from "@/lib/utils";

const SPEAKER_STYLE: Record<string, string> = {
  caller: "text-blue-700 dark:text-blue-400",
  callee: "text-blue-700 dark:text-blue-400",
  operator: "text-emerald-700 dark:text-emerald-400",
  agent: "text-violet-700 dark:text-violet-400",
  system: "text-muted-foreground",
};

export function Transcript({
  segments,
  partial,
  autoScroll,
  empty = "No transcript.",
}: {
  segments: TranscriptSegment[];
  partial?: TranscriptSegment | null;
  autoScroll?: boolean;
  empty?: string;
}) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (autoScroll) end.current?.scrollIntoView({ block: "nearest" });
  }, [autoScroll, segments.length, partial?.text]);

  if (!segments.length && !partial) return <p className="text-sm text-muted-foreground">{empty}</p>;
  const ms = (v: number | null) =>
    v == null ? "" : `${Math.floor(v / 60000)}:${String(Math.floor((v % 60000) / 1000)).padStart(2, "0")}`;
  return (
    <div className="space-y-2 text-sm">
      {[...segments, ...(partial ? [partial] : [])].map((s) => (
        <div key={s.id} className={cn("flex gap-2", !s.is_final && "opacity-60")}>
          <span className="w-10 shrink-0 pt-0.5 font-mono text-[11px] text-muted-foreground">{ms(s.start_ms)}</span>
          <p>
            <span className={cn("mr-1.5 text-xs font-semibold uppercase", SPEAKER_STYLE[s.speaker])}>{s.speaker}</span>
            {s.text}
            {!s.is_final && "…"}
          </p>
        </div>
      ))}
      <div ref={end} />
    </div>
  );
}
