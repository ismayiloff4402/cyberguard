"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { api, ApiError } from "@/lib/api";
import type { Domain, Plan } from "@/lib/types";
import { formatDateTime, formatInterval } from "@/lib/format";

export const MONITORING_INTERVALS = [6, 12, 24, 72, 168];

export function MonitoringControls({ domain, plan, onChange, compact = false }: { domain: Domain; plan: Plan; onChange: (d: Domain) => void; compact?: boolean }) {
  const [busy, setBusy] = useState(false);
  const allowed = MONITORING_INTERVALS.filter((h) => h >= plan.min_monitoring_interval_hours);
  const blocked = !plan.monitoring_enabled ? "plan" : !domain.verified ? "verify" : null;

  const update = async (body: Partial<Pick<Domain, "monitoring_enabled" | "monitoring_interval_hours">>) => {
    setBusy(true);
    try {
      const d = await api<Domain>(`/domains/${domain.id}`, { method: "PATCH", body });
      onChange(d);
      toast.success(d.monitoring_enabled ? `Monitoring ${formatInterval(d.monitoring_interval_hours).toLowerCase()}` : "Monitoring turned off");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Monitoring could not be updated.");
    } finally {
      setBusy(false);
    }
  };

  const interval = allowed.includes(domain.monitoring_interval_hours) ? domain.monitoring_interval_hours : allowed[allowed.length - 1];

  return (
    <div className={compact ? "flex flex-wrap items-center gap-3" : "space-y-4"}>
      <label className="flex items-center gap-3 text-sm">
        <Switch
          checked={domain.monitoring_enabled}
          disabled={busy || (blocked !== null && !domain.monitoring_enabled)}
          onCheckedChange={(checked) => update(checked ? { monitoring_enabled: true, monitoring_interval_hours: interval } : { monitoring_enabled: false })}
          aria-label={`Scheduled monitoring for ${domain.hostname}`}
        />
        {!compact && <span>{domain.monitoring_enabled ? "Scheduled monitoring is on" : "Scheduled monitoring is off"}</span>}
      </label>
      {plan.monitoring_enabled && (
        <Select
          value={String(interval)}
          disabled={busy || blocked !== null}
          onValueChange={(v) => update({ monitoring_interval_hours: Number(v) })}
        >
          <SelectTrigger className={compact ? "h-8 w-40" : "w-56"} aria-label="How often">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {allowed.map((h) => (
              <SelectItem key={h} value={String(h)}>
                {formatInterval(h)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
      {!compact && domain.monitoring_enabled && domain.next_scan_at && (
        <p className="text-sm text-muted-foreground">Next assessment around {formatDateTime(domain.next_scan_at)}.</p>
      )}
      {!compact && blocked === "plan" && (
        <p className="text-sm text-muted-foreground">
          Scheduled monitoring is included in the Business and Pro plans.{" "}
          <Link href="/billing" className="text-link hover:underline">
            Compare plans
          </Link>
        </p>
      )}
      {!compact && blocked === "verify" && <p className="text-sm text-muted-foreground">Verify ownership of this domain to turn on scheduled monitoring.</p>}
      {compact && blocked === "verify" && <span className="text-xs text-muted-foreground">Verify ownership first</span>}
    </div>
  );
}
