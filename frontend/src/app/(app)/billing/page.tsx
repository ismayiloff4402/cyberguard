"use client";

import { useState } from "react";
import { Info, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PageHeader } from "@/components/app/page-header";
import { ErrorState, PageSkeleton } from "@/components/app/states";
import { useMe } from "@/components/app/me-context";
import { FieldError } from "@/components/app/auth-layout";
import { CycleToggle, PlanCards, planPrice, type Cycle } from "@/components/marketing/plan-cards";
import { api, ApiError, useApi } from "@/lib/api";
import type { BillingOverview, CheckoutResult, Plan } from "@/lib/types";
import { formatDate, formatMoney } from "@/lib/format";

function Meter({ label, used, limit }: { label: string; used: number; limit: number }) {
  const pct = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0;
  const warn = pct >= 80;
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between text-sm">
        <span>{label}</span>
        <span className="tabular text-muted-foreground">
          <span className="font-semibold text-foreground">{used}</span> of {limit}
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-[#1b273f]" role="meter" aria-valuenow={used} aria-valuemin={0} aria-valuemax={limit} aria-label={label}>
        <div className="h-full rounded-full" style={{ width: `${Math.max(pct, used > 0 ? 2 : 0)}%`, background: warn ? "var(--sev-medium)" : "var(--chart-1)" }} />
      </div>
    </div>
  );
}

const STATUS_VARIANT = { pending: "warn", approved: "ok", rejected: "danger", canceled: "outline" } as const;

export default function BillingPage() {
  const { me } = useMe();
  const { data, error, isLoading, mutate } = useApi<BillingOverview>("/billing");
  const [cycle, setCycle] = useState<Cycle>("monthly");
  const [chosen, setChosen] = useState<Plan | null>(null);
  const [company, setCompany] = useState("");
  const [taxId, setTaxId] = useState("");
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error?.message ?? "Unknown error"} onRetry={() => mutate()} />;

  const isOwner = me?.organization.role === "owner" || me?.organization.role === "admin";
  const pending = data.requests.find((r) => r.status === "pending");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!chosen) return;
    if (taxId && !/^[0-9A-Za-z\- ]*$/.test(taxId)) return setFormError("The tax ID can contain only letters, numbers, spaces and dashes.");
    setBusy(true);
    setFormError(null);
    try {
      const res = await api<CheckoutResult>("/billing/checkout", {
        method: "POST",
        body: { plan_code: chosen.code, cycle, company_name: company.trim(), tax_id: taxId.trim() },
      });
      if (res.redirect_url) {
        window.location.assign(res.redirect_url);
        return;
      }
      setChosen(null);
      setMessage(res.message);
      toast.success("Upgrade requested");
      mutate();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "The request could not be sent.");
    } finally {
      setBusy(false);
    }
  };

  const cancel = async (id: string) => {
    try {
      await api(`/billing/requests/${id}/cancel`, { method: "POST" });
      toast.success("Request cancelled");
      mutate();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "The request could not be cancelled.");
    }
  };

  const plan = data.current_plan;
  const lapsed = data.subscribed_plan_code !== plan.code;

  return (
    <>
      <PageHeader title="Plan and billing" description="Change your plan, see what you use, and follow the status of upgrade requests." />

      <div className="mb-8 grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{plan.name} plan</CardTitle>
              <CardDescription>
                {plan.code === "free"
                  ? "Free, no expiry."
                  : `${data.billing_cycle === "yearly" ? "Yearly" : "Monthly"} billing, paid until ${formatDate(data.current_period_end)}.`}
              </CardDescription>
            </div>
            <Badge variant={data.subscription_status === "active" ? "ok" : "warn"}>{data.subscription_status.replace("_", " ")}</Badge>
          </CardHeader>
          <CardContent className="space-y-5">
            {lapsed && (
              <Alert variant="warning">
                <AlertDescription>Your paid period has ended, so the Free plan limits apply. Request a renewal below to restore your plan.</AlertDescription>
              </Alert>
            )}
            <Meter label="Domains" used={data.usage.domains_used} limit={data.usage.domains_limit} />
            <Meter label="Manual assessments this month" used={data.usage.manual_scans_used} limit={data.usage.manual_scans_limit} />
            <p className="text-xs text-muted-foreground">The monthly allowance resets on the first day of each month. Failed assessments are not counted.</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>How payment works</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 pt-3 text-sm text-muted-foreground">
            <p>
              Payment method: <span className="text-foreground">{data.provider.name}</span>.
            </p>
            {!data.provider.self_service_checkout && (
              <p>
                Online card payment is not enabled yet. When you request an upgrade we issue an invoice to your company; your plan is activated as soon as
                payment is confirmed. Prices are in AZN and can be paid by bank transfer.
              </p>
            )}
            {message && (
              <Alert variant="success">
                <AlertDescription>{message}</AlertDescription>
              </Alert>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Plans</h2>
        <CycleToggle cycle={cycle} onChange={setCycle} />
      </div>
      <PlanCards
        plans={data.plans}
        cycle={cycle}
        currentCode={plan.code}
        action={(p) =>
          p.code === "free" ? (
            <p className="text-sm text-muted-foreground">{plan.code === "free" ? "Your current plan." : "Available any time."}</p>
          ) : (
            <Button
              className="w-full"
              variant={p.code === "business" ? "default" : "secondary"}
              disabled={!isOwner}
              onClick={() => {
                setChosen(p);
                setFormError(null);
                setCompany(me?.organization.name ?? "");
              }}
            >
              {p.code === plan.code ? `Renew ${p.name}` : `Upgrade to ${p.name}`}
            </Button>
          )
        }
      />
      {!isOwner && <p className="mt-3 text-sm text-muted-foreground">Only the account owner can change the plan.</p>}
      {pending && (
        <p className="mt-4 flex items-center gap-2 text-sm text-muted-foreground">
          <Info className="size-4" /> A request for {pending.plan_code} ({pending.billing_cycle}) is waiting for payment confirmation. A new request replaces it.
        </p>
      )}

      <Card className="mt-8">
        <CardHeader>
          <CardTitle>Upgrade requests and invoices</CardTitle>
        </CardHeader>
        <CardContent className="px-0 pb-1 pt-3">
          {data.requests.length === 0 ? (
            <p className="px-5 pb-4 text-sm text-muted-foreground">No requests yet.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Requested</TableHead>
                  <TableHead>Plan</TableHead>
                  <TableHead>Amount</TableHead>
                  <TableHead>Invoice</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">
                    <span className="sr-only">Actions</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.requests.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="whitespace-nowrap">{formatDate(r.created_at)}</TableCell>
                    <TableCell className="capitalize">
                      {r.plan_code}, {r.billing_cycle}
                    </TableCell>
                    <TableCell className="tabular">{formatMoney(r.amount, r.currency)}</TableCell>
                    <TableCell className="text-muted-foreground">{r.invoice_number ?? "—"}</TableCell>
                    <TableCell>
                      <Badge variant={STATUS_VARIANT[r.status]} className="capitalize">
                        {r.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      {r.status === "pending" && isOwner && (
                        <Button variant="ghost" size="sm" onClick={() => cancel(r.id)}>
                          Cancel
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={chosen !== null} onOpenChange={(v) => !v && setChosen(null)}>
        <DialogContent>
          {chosen && (
            <form onSubmit={submit} className="grid gap-4">
              <DialogHeader>
                <DialogTitle>Request the {chosen.name} plan</DialogTitle>
                <DialogDescription>
                  {planPrice(chosen, cycle).main} {planPrice(chosen, cycle).note}. We e-mail you an invoice for these company details.
                </DialogDescription>
              </DialogHeader>
              <div className="space-y-1.5">
                <Label htmlFor="company">Company name for the invoice</Label>
                <Input id="company" maxLength={200} value={company} onChange={(e) => setCompany(e.target.value)} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="taxid">
                  Tax ID (VÖEN) <span className="font-normal text-muted-foreground">(optional)</span>
                </Label>
                <Input id="taxid" maxLength={32} value={taxId} onChange={(e) => setTaxId(e.target.value)} inputMode="numeric" />
              </div>
              <div className="flex items-center justify-between rounded-md border px-3 py-2 text-sm">
                <span>Billing period</span>
                <CycleToggle cycle={cycle} onChange={setCycle} />
              </div>
              <FieldError message={formError} />
              <DialogFooter>
                <Button type="button" variant="ghost" onClick={() => setChosen(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={busy}>
                  {busy && <Loader2 className="animate-spin" />}
                  Request invoice
                </Button>
              </DialogFooter>
            </form>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
