import Link from "next/link";
import type { ScoreBreakdown } from "@/lib/types";
import { SEVERITY_WEIGHTS, gradeFor } from "@/lib/score";
import { SEVERITY_LABEL, SEVERITY_ORDER } from "@/lib/format";
import { SeverityIcon } from "@/components/security/severity";
import { cn } from "@/lib/utils";

/**
 * The score ledger: the exact arithmetic behind a score, line by line.
 * score = max(0, 100 − sum of deductions)
 */
export function ScoreLedger({
  breakdown,
  score,
  grade,
  scanId,
  className,
}: {
  breakdown: ScoreBreakdown;
  score: number;
  grade: string | null;
  scanId?: string;
  className?: string;
}) {
  const total = breakdown.deductions.reduce((a, d) => a + d.points, 0);
  const floored = 100 - total < 0;
  return (
    <div className={cn("text-sm", className)}>
      <table className="w-full border-collapse">
        <caption className="sr-only">Score calculation</caption>
        <tbody>
          <tr className="border-b border-dashed border-border-strong">
            <td className="py-2 pr-3 text-muted-foreground" colSpan={2}>
              Starting score
            </td>
            <td className="tabular py-2 text-right font-medium">100</td>
          </tr>
          {breakdown.deductions.length === 0 && (
            <tr className="border-b border-dashed border-border-strong">
              <td className="py-2 pr-3 text-muted-foreground" colSpan={2}>
                No deductions: no issues were found in the checks that could be assessed.
              </td>
              <td className="tabular py-2 text-right">0</td>
            </tr>
          )}
          {breakdown.deductions.map((d) => (
            <tr key={d.key} className="border-b border-border/70 align-top">
              <td className="w-6 py-2 pr-2">
                <SeverityIcon severity={d.severity} />
              </td>
              <td className="py-2 pr-3">
                {scanId ? (
                  <Link href={`/scans/${scanId}/findings/${d.key}`} className="hover:text-link hover:underline">
                    {d.title}
                  </Link>
                ) : (
                  d.title
                )}
                <span className="block text-xs text-muted-foreground">
                  {d.severity_label} in {d.category_label}
                </span>
              </td>
              <td className="tabular whitespace-nowrap py-2 text-right font-medium text-foreground">−{d.points}</td>
            </tr>
          ))}
          <tr>
            <td className="pt-3 pr-3 font-semibold" colSpan={2}>
              Score {floored && <span className="font-normal text-muted-foreground">(deductions exceed 100, so the score stops at 0)</span>}
            </td>
            <td className="tabular whitespace-nowrap pt-3 text-right text-base font-semibold">
              {score} <span className="text-muted-foreground">/ 100, grade {grade ?? gradeFor(score)}</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
        Assessed {breakdown.coverage.assessed} of {breakdown.coverage.total} checks. Checks that could not be assessed and
        informational notes never lower the score.
      </p>
    </div>
  );
}

/** Weights and grade bands, used on the landing page and in the ledger footnote. */
export function ScoringRules({ compact = false }: { compact?: boolean }) {
  return (
    <div className={cn("grid gap-6", compact ? "sm:grid-cols-2" : "md:grid-cols-2")}>
      <div>
        <h3 className="mb-2 text-sm font-medium">Deduction per issue</h3>
        <table className="w-full text-sm">
          <tbody>
            {SEVERITY_ORDER.map((s) => (
              <tr key={s} className="border-b border-border/70 last:border-0">
                <td className="py-1.5">
                  <span className="inline-flex items-center gap-2">
                    <SeverityIcon severity={s} />
                    {SEVERITY_LABEL[s]}
                  </span>
                </td>
                <td className="tabular py-1.5 text-right font-medium">{SEVERITY_WEIGHTS[s] === 0 ? "0" : `−${SEVERITY_WEIGHTS[s]}`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div>
        <h3 className="mb-2 text-sm font-medium">Grade bands</h3>
        <table className="w-full text-sm">
          <tbody>
            {[
              ["A", "90 to 100"],
              ["B", "80 to 89"],
              ["C", "65 to 79"],
              ["D", "50 to 64"],
              ["F", "below 50"],
            ].map(([g, range]) => (
              <tr key={g} className="border-b border-border/70 last:border-0">
                <td className="py-1.5 font-medium">{g}</td>
                <td className="tabular py-1.5 text-right text-muted-foreground">{range}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
