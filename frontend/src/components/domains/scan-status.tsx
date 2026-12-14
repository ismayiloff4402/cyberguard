import { CircleCheck, CircleX, Clock, Loader2 } from "lucide-react";
import type { ScanStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

const MAP: Record<ScanStatus, { label: string; Icon: typeof Clock; cls: string; spin?: boolean }> = {
  queued: { label: "Queued", Icon: Clock, cls: "text-muted-foreground" },
  running: { label: "Running", Icon: Loader2, cls: "text-[#8db4ff]", spin: true },
  completed: { label: "Completed", Icon: CircleCheck, cls: "text-ok" },
  failed: { label: "Failed", Icon: CircleX, cls: "text-sev-critical" },
};

export function ScanStatusLabel({ status, className }: { status: ScanStatus; className?: string }) {
  const { label, Icon, cls, spin } = MAP[status] ?? MAP.queued;
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-sm", cls, className)}>
      <Icon className={cn("size-4", spin && "animate-spin")} aria-hidden />
      {label}
    </span>
  );
}
