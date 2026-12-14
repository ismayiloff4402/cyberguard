import { Check } from "lucide-react";
import type { Plan } from "@/lib/types";
import { formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

export type Cycle = "monthly" | "yearly";

export function planPrice(plan: Plan, cycle: Cycle): { main: string; note: string } {
  const monthly = Number(plan.price_monthly);
  const yearly = Number(plan.price_yearly);
  if (monthly === 0 && yearly === 0) return { main: "Free", note: "No card needed" };
  if (cycle === "yearly") {
    const saving = monthly * 12 - yearly;
    return {
      main: formatMoney(yearly, plan.currency),
      note: saving > 0 ? `per year, saves ${formatMoney(saving, plan.currency)}` : "per year",
    };
  }
  return { main: formatMoney(monthly, plan.currency), note: "per month" };
}

/** Plan comparison. Prices and limits come from the API, so they can be changed without a deploy. */
export function PlanCards({
  plans,
  cycle,
  highlight = "business",
  currentCode,
  action,
}: {
  plans: Plan[];
  cycle: Cycle;
  highlight?: string;
  currentCode?: string;
  action: (plan: Plan) => React.ReactNode;
}) {
  return (
    <div className="grid gap-4 md:grid-cols-3">
      {plans.map((p) => {
        const price = planPrice(p, cycle);
        const featured = p.code === highlight;
        return (
          <section
            key={p.code}
            className={cn(
              "flex flex-col rounded-lg border bg-card p-6",
              featured && "border-[#3a5f9e] bg-[#0f1a31]",
              currentCode === p.code && "ring-1 ring-[#4f8cff]/60",
            )}
            aria-label={`${p.name} plan`}
          >
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-lg font-semibold">{p.name}</h3>
              {currentCode === p.code ? (
                <span className="rounded-md border border-[#2f4f86] px-1.5 py-0.5 text-xs text-[#a9c6ff]">Current plan</span>
              ) : featured ? (
                <span className="text-xs text-[#a9c6ff]">Recommended</span>
              ) : null}
            </div>
            <p className="mt-1 min-h-10 text-sm text-muted-foreground">{p.description}</p>
            <p className="mt-5">
              <span className="tabular text-3xl font-semibold tracking-tight">{price.main}</span>
            </p>
            <p className="text-sm text-muted-foreground">{price.note}</p>
            <ul className="mt-6 flex-1 space-y-2.5 text-sm">
              {p.features.map((f) => (
                <li key={f} className="flex gap-2">
                  <Check className="mt-0.5 size-4 shrink-0 text-[#8db4ff]" aria-hidden />
                  {f}
                </li>
              ))}
            </ul>
            <div className="mt-6">{action(p)}</div>
          </section>
        );
      })}
    </div>
  );
}

export function CycleToggle({ cycle, onChange }: { cycle: Cycle; onChange: (c: Cycle) => void }) {
  return (
    <div role="radiogroup" aria-label="Billing period" className="inline-flex rounded-md border border-border-strong p-0.5 text-sm">
      {(["monthly", "yearly"] as const).map((c) => (
        <button
          key={c}
          role="radio"
          aria-checked={cycle === c}
          onClick={() => onChange(c)}
          className={cn("rounded-[5px] px-3 py-1.5", cycle === c ? "bg-secondary font-medium text-foreground" : "text-muted-foreground hover:text-foreground")}
        >
          {c === "monthly" ? "Monthly" : "Yearly"}
        </button>
      ))}
    </div>
  );
}
