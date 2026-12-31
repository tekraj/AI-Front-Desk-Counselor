import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

const TONES = {
  green: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20",
  blue: "bg-blue-500/10 text-blue-700 dark:text-blue-400 border-blue-500/20",
  amber: "bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/20",
  red: "bg-red-500/10 text-red-700 dark:text-red-400 border-red-500/20",
  gray: "bg-muted text-muted-foreground border-border",
  violet: "bg-violet-500/10 text-violet-700 dark:text-violet-400 border-violet-500/20",
} as const;

export type Tone = keyof typeof TONES;

const STATUS_TONES: Record<string, Tone> = {
  active: "green", online: "green", uploaded: "green", completed: "green", up: "green", ok: "green",
  in_progress: "blue", ringing: "amber", initiated: "amber", waiting: "amber", uploading: "amber",
  connecting: "amber", degraded: "amber", unknown: "gray",
  inactive: "gray", closed: "gray", offline: "gray", disabled: "gray", cancelled: "gray",
  missed: "red", failed: "red", rejected: "red", busy: "red", no_answer: "red", down: "red", error: "red",
  ai: "violet", human: "blue",
};

export function StatusBadge({
  status,
  label,
  tone,
  pulse,
  className,
}: {
  status: string;
  label?: string;
  tone?: Tone;
  pulse?: boolean;
  className?: string;
}) {
  const t = tone ?? STATUS_TONES[status] ?? "gray";
  return (
    <Badge variant="outline" className={cn("gap-1.5 font-medium capitalize", TONES[t], className)}>
      <span className={cn("size-1.5 rounded-full bg-current", pulse && "animate-pulse")} />
      {label ?? status.replace(/_/g, " ")}
    </Badge>
  );
}
