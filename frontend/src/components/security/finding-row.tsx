import Link from "next/link";
import { ChevronRight } from "lucide-react";
import type { Finding } from "@/lib/types";
import { SeverityBadge, StatusBadge } from "@/components/security/severity";
import { RichText } from "@/components/security/rich-text";

export function FindingRow({ finding, scanId }: { finding: Finding; scanId: string }) {
  return (
    <li>
      <Link
        href={`/scans/${scanId}/findings/${finding.key}`}
        className="group grid grid-cols-[1fr_auto] items-start gap-x-4 gap-y-2 px-5 py-4 transition-colors sm:flex hover:bg-accent/40 focus-visible:bg-accent/40"
      >
        <div className="col-span-2 shrink-0 sm:w-28 sm:pt-0.5">
          {finding.status === "fail" ? (
            <SeverityBadge severity={finding.severity} label={finding.severity_label} />
          ) : (
            <StatusBadge status={finding.status} label={finding.status_label} />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <p className="font-medium leading-6 group-hover:text-link">{finding.title}</p>
          <p className="mt-0.5 line-clamp-2 text-sm text-muted-foreground [overflow-wrap:anywhere]"><RichText text={finding.description} plain /></p>
          <p className="mt-1 text-xs text-subtle">
            {finding.category_label}, {finding.check_name}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-3 pt-0.5">
          {finding.deduction > 0 && <span className="tabular text-sm font-medium">−{finding.deduction}</span>}
          <ChevronRight className="size-4 text-subtle group-hover:text-foreground" aria-hidden />
        </div>
      </Link>
    </li>
  );
}
