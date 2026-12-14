"use client";

import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { CycleToggle, PlanCards, type Cycle } from "@/components/marketing/plan-cards";
import type { Plan } from "@/lib/types";

export function PricingSection({ plans }: { plans: Plan[] }) {
  const [cycle, setCycle] = useState<Cycle>("monthly");
  return (
    <div>
      <div className="mb-6 flex justify-end">
        <CycleToggle cycle={cycle} onChange={setCycle} />
      </div>
      <PlanCards
        plans={plans}
        cycle={cycle}
        action={(p) => (
          <Button asChild className="w-full" variant={p.code === "business" ? "default" : "secondary"}>
            <Link href="/register">{p.code === "free" ? "Start free" : `Start with ${p.name}`}</Link>
          </Button>
        )}
      />
    </div>
  );
}
