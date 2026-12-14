"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Switch } from "@/components/ui/switch";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import type { Me } from "@/lib/types";
import { useMe } from "@/components/app/me-context";

type OrgFlag = "notify_new_critical" | "notify_score_drop" | "notify_cert_expiry" | "notify_scan_completed";

const FLAGS: { key: OrgFlag; label: string; hint: string }[] = [
  { key: "notify_new_critical", label: "New Critical or High issues", hint: "When an assessment finds a serious issue that was not there before." },
  { key: "notify_score_drop", label: "Score drops", hint: "When the score falls by at least the number of points below." },
  { key: "notify_cert_expiry", label: "Certificate expiring", hint: "When the website certificate expires within 14 days, or has expired." },
  { key: "notify_scan_completed", label: "Every scheduled assessment", hint: "A short summary after each scheduled run, even when nothing changed." },
];

export function NotificationSettings() {
  const { me, refresh } = useMe();
  const [threshold, setThreshold] = useState<string>("");
  const [busy, setBusy] = useState(false);
  if (!me) return null;
  const org = me.organization;
  const canEdit = org.role === "owner" || org.role === "admin";

  const patchOrg = async (body: Partial<Me["organization"]>) => {
    setBusy(true);
    try {
      const updated = await api<Me>("/org", { method: "PATCH", body });
      refresh(updated, { revalidate: false });
      toast.success("Alert settings saved");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Settings could not be saved.");
    } finally {
      setBusy(false);
    }
  };
  const patchMe = async (email_notifications: boolean) => {
    setBusy(true);
    try {
      const updated = await api<Me>("/me", { method: "PATCH", body: { email_notifications } });
      refresh(updated, { revalidate: false });
      toast.success(email_notifications ? "Alerts will be e-mailed to you" : "Alert e-mails turned off for you");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Settings could not be saved.");
    } finally {
      setBusy(false);
    }
  };

  const thresholdValue = threshold === "" ? String(org.score_drop_threshold) : threshold;

  return (
    <div className="space-y-5">
      <ul className="space-y-4">
        {FLAGS.map((f) => (
          <li key={f.key} className="flex items-start justify-between gap-4">
            <div>
              <p className="text-sm font-medium">{f.label}</p>
              <p className="text-xs text-muted-foreground">{f.hint}</p>
            </div>
            <Switch checked={org[f.key]} disabled={busy || !canEdit} onCheckedChange={(v) => patchOrg({ [f.key]: v })} aria-label={f.label} />
          </li>
        ))}
      </ul>
      <form
        className="flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          const n = Number(thresholdValue);
          if (!Number.isInteger(n) || n < 1 || n > 50) return toast.error("Enter a whole number from 1 to 50.");
          patchOrg({ score_drop_threshold: n });
        }}
      >
        <div className="space-y-1">
          <label htmlFor="threshold" className="text-sm">
            Alert when the score drops by
          </label>
          <div className="flex items-center gap-2">
            <Input id="threshold" type="number" min={1} max={50} className="w-20" value={thresholdValue} disabled={!canEdit} onChange={(e) => setThreshold(e.target.value)} />
            <span className="text-sm text-muted-foreground">points or more</span>
          </div>
        </div>
        <Button type="submit" variant="secondary" size="sm" disabled={busy || !canEdit || Number(thresholdValue) === org.score_drop_threshold}>
          Save
        </Button>
      </form>
      {!canEdit && <p className="text-xs text-muted-foreground">Only the account owner can change these settings.</p>}
      <div className="flex items-start justify-between gap-4 border-t pt-4">
        <div>
          <p className="text-sm font-medium">Send alerts to {me.user.email}</p>
          <p className="text-xs text-muted-foreground">
            {me.plan.email_notifications ? "Alerts are always listed on this page as well." : `E-mail alerts are included in the Business and Pro plans.`}
          </p>
        </div>
        <Switch checked={me.user.email_notifications} disabled={busy} onCheckedChange={patchMe} aria-label="E-mail alerts to me" />
      </div>
    </div>
  );
}
