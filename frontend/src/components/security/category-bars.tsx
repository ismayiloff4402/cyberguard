import type { CategoryScore } from "@/lib/types";
import { scoreTone, TONE_COLOR } from "@/lib/score";

const ORDER = ["web", "tls", "email", "dns"];

/** One horizontal meter per category, value labelled in text. */
export function CategoryBars({ categories }: { categories: Record<string, CategoryScore> }) {
  const rows = ORDER.filter((k) => categories[k]).map((k) => ({ key: k, ...categories[k] }));
  return (
    <ul className="space-y-3.5">
      {rows.map((c) => {
        const tone = scoreTone(c.score);
        return (
          <li key={c.key}>
            <div className="mb-1.5 flex items-baseline justify-between gap-3 text-sm">
              <span className="font-medium">{c.label}</span>
              {c.assessed ? (
                <span className="tabular text-muted-foreground">
                  <span className="font-semibold text-foreground">{c.score}</span> / 100
                  <span className="ml-2 text-xs">
                    {c.failed} {c.failed === 1 ? "issue" : "issues"}, {c.passed} passed
                  </span>
                </span>
              ) : (
                <span className="text-xs text-muted-foreground">Not assessed</span>
              )}
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-[#1b273f]" aria-hidden>
              {c.assessed && (
                <div className="h-full rounded-full" style={{ width: `${Math.max(c.score, 2)}%`, background: TONE_COLOR[tone] }} />
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
