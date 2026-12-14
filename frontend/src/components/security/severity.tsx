import { CircleAlert, CircleCheck, CircleDashed, Info, OctagonAlert, TriangleAlert } from "lucide-react";
import type { FindingStatus, Severity } from "@/lib/types";
import { SEVERITY_LABEL } from "@/lib/format";
import { cn } from "@/lib/utils";

export const SEVERITY_STYLE: Record<Severity, { text: string; bg: string; border: string; dot: string; color: string }> = {
  critical: { text: "text-sev-critical", bg: "bg-sev-critical/10", border: "border-sev-critical/40", dot: "bg-sev-critical", color: "var(--sev-critical)" },
  high: { text: "text-sev-high", bg: "bg-sev-high/10", border: "border-sev-high/40", dot: "bg-sev-high", color: "var(--sev-high)" },
  medium: { text: "text-sev-medium", bg: "bg-sev-medium/10", border: "border-sev-medium/40", dot: "bg-sev-medium", color: "var(--sev-medium)" },
  low: { text: "text-sev-low", bg: "bg-sev-low/10", border: "border-sev-low/40", dot: "bg-sev-low", color: "var(--sev-low)" },
  info: { text: "text-sev-info", bg: "bg-sev-info/10", border: "border-sev-info/40", dot: "bg-sev-info", color: "var(--sev-info)" },
};

const SEVERITY_ICON = { critical: OctagonAlert, high: TriangleAlert, medium: CircleAlert, low: Info, info: Info } as const;

export function SeverityIcon({ severity, className }: { severity: Severity; className?: string }) {
  const Icon = SEVERITY_ICON[severity];
  return <Icon aria-hidden className={cn("size-4 shrink-0", SEVERITY_STYLE[severity].text, className)} />;
}

/** Severity is always shown as icon + word, never colour alone. */
export function SeverityBadge({ severity, label, className }: { severity: Severity; label?: string; className?: string }) {
  const s = SEVERITY_STYLE[severity];
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-1.5 py-0.5 text-xs font-medium", s.text, s.bg, s.border, className)}>
      <SeverityIcon severity={severity} className="size-3.5" />
      {label ?? SEVERITY_LABEL[severity]}
    </span>
  );
}

export function StatusBadge({ status, label, severity, className }: { status: FindingStatus; label?: string; severity?: Severity; className?: string }) {
  if (status === "fail" && severity) return <SeverityBadge severity={severity} className={className} />;
  const map = {
    pass: { Icon: CircleCheck, cls: "text-ok border-ok/40 bg-ok/10", text: "Passed" },
    info: { Icon: Info, cls: "text-sev-info border-sev-info/40 bg-sev-info/10", text: "Info" },
    not_assessed: { Icon: CircleDashed, cls: "text-muted-foreground border-border-strong", text: "Not assessed" },
    fail: { Icon: TriangleAlert, cls: "text-sev-high border-sev-high/40 bg-sev-high/10", text: "Issue" },
  } as const;
  const { Icon, cls, text } = map[status];
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-1.5 py-0.5 text-xs font-medium", cls, className)}>
      <Icon aria-hidden className="size-3.5" />
      {label ?? text}
    </span>
  );
}
