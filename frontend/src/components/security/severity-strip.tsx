import Link from "next/link";
import type { Severity } from "@/lib/types";
import { SEVERITY_LABEL, SEVERITY_ORDER } from "@/lib/format";
import { SeverityIcon } from "@/components/security/severity";
import { cn } from "@/lib/utils";

/** Open issue counts by severity: numbers first, with icon + word for each level. */
export function SeverityStrip({
  counts,
  include = ["critical", "high", "medium", "low"],
  href,
  className,
}: {
  counts: Partial<Record<Severity, number>>;
  include?: Severity[];
  href?: string;
  className?: string;
}) {
  const items = SEVERITY_ORDER.filter((s) => include.includes(s));
  return (
    <dl className={cn("grid grid-cols-2 gap-px overflow-hidden rounded-md bg-border sm:grid-cols-4", className)}>
      {items.map((s) => {
        const n = counts[s] ?? 0;
        const body = (
          <>
            <dt className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <SeverityIcon severity={s} className="size-3.5" />
              {SEVERITY_LABEL[s]}
            </dt>
            <dd className={cn("tabular mt-1 text-2xl font-semibold", n === 0 && "text-subtle")}>{n}</dd>
          </>
        );
        return (
          <div key={s} className="bg-card px-4 py-3">
            {href ? (
              <Link href={href} className="block">
                {body}
              </Link>
            ) : (
              body
            )}
          </div>
        );
      })}
    </dl>
  );
}
