"use client";

import { useState } from "react";
import { Loader2, Search } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PageHeader } from "@/components/app/page-header";
import { ErrorState, PageSkeleton } from "@/components/app/states";
import { useMe } from "@/components/app/me-context";
import { DailyBars } from "@/components/charts/daily-bars";
import { api, ApiError, useApi } from "@/lib/api";
import type { AdminOrg, AdminStats, AuditEntry, BillingRequest, EmailLogEntry, Plan, Ticket } from "@/lib/types";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";

async function act<T>(fn: () => Promise<T>, ok: string): Promise<T | undefined> {
  try {
    const res = await fn();
    toast.success(ok);
    return res;
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : "The change could not be saved.");
    return undefined;
  }
}

function Stat({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <div className="bg-card px-4 py-3">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="tabular mt-1 text-2xl font-semibold">{value}</dd>
      {hint && <dd className="text-xs text-subtle">{hint}</dd>}
    </div>
  );
}

function Overview() {
  const [days, setDays] = useState(30);
  const { data, error, mutate } = useApi<AdminStats>(`/admin/stats?days=${days}`);
  if (error) return <ErrorState message={error.message} onRetry={() => mutate()} />;
  if (!data) return <PageSkeleton />;
  const paid = Object.entries(data.plan_distribution).filter(([k]) => k !== "free").reduce((a, [, v]) => a + v, 0);
  return (
    <div className="space-y-6">
      <div className="flex justify-end">
        <Select value={String(days)} onValueChange={(v) => setDays(Number(v))}>
          <SelectTrigger className="h-8 w-40" aria-label="Period">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {[7, 30, 90, 365].map((d) => (
              <SelectItem key={d} value={String(d)}>
                Last {d} days
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border md:grid-cols-4">
        <Stat label="Organizations" value={data.organizations} hint={`${paid} on paid plans`} />
        <Stat label="Active in period" value={data.active_organizations_period} hint="organizations with activity" />
        <Stat label="Estimated MRR" value={formatMoney(data.estimated_mrr, data.currency)} hint="active paid subscriptions" />
        <Stat label="Users" value={data.users} />
        <Stat label="Domains" value={data.domains} hint={`${data.verified_domains} verified, ${data.monitored_domains} monitored`} />
        <Stat label="Assessments in period" value={data.scans_period} hint={`${data.failed_scans_period} failed`} />
        <Stat label="Pending upgrade requests" value={data.pending_billing_requests} />
        <Stat label="Open support tickets" value={data.open_tickets} />
      </dl>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Sign-ups per day</CardTitle>
          </CardHeader>
          <CardContent>
            <DailyBars data={data.signups_daily} days={days} unit="sign-ups" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Assessments per day</CardTitle>
          </CardHeader>
          <CardContent>
            <DailyBars data={data.scans_daily} days={days} unit="assessments" />
          </CardContent>
        </Card>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Plans</CardTitle>
          </CardHeader>
          <CardContent className="pt-3">
            <table className="w-full text-sm">
              <tbody>
                {Object.entries(data.plan_distribution).map(([k, v]) => (
                  <tr key={k} className="border-b border-border/70 last:border-0">
                    <td className="py-1.5 capitalize">{k}</td>
                    <td className="tabular py-1.5 text-right">{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Product events</CardTitle>
          </CardHeader>
          <CardContent className="pt-3">
            <table className="w-full text-sm">
              <tbody>
                {Object.entries(data.events)
                  .sort((a, b) => b[1] - a[1])
                  .map(([k, v]) => (
                    <tr key={k} className="border-b border-border/70 last:border-0">
                      <td className="py-1.5 font-mono text-xs">{k}</td>
                      <td className="tabular py-1.5 text-right">{v}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function Customers({ plans }: { plans: Plan[] }) {
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const { data, error, mutate } = useApi<AdminOrg[]>(`/admin/organizations?limit=100&q=${encodeURIComponent(query)}`);
  const [editing, setEditing] = useState<AdminOrg | null>(null);
  const [form, setForm] = useState({ plan_code: "", subscription_status: "", current_period_end: "" });
  const [busy, setBusy] = useState(false);

  const open = (o: AdminOrg) => {
    setEditing(o);
    setForm({ plan_code: o.plan_code, subscription_status: o.subscription_status, current_period_end: o.current_period_end?.slice(0, 10) ?? "" });
  };
  const save = async () => {
    if (!editing) return;
    setBusy(true);
    const body: Record<string, string> = { plan_code: form.plan_code, subscription_status: form.subscription_status };
    if (form.current_period_end) body.current_period_end = new Date(`${form.current_period_end}T23:59:59Z`).toISOString();
    const ok = await act(() => api(`/admin/organizations/${editing.id}`, { method: "PATCH", body }), "Organization updated");
    setBusy(false);
    if (ok) {
      setEditing(null);
      mutate();
    }
  };
  const toggleUser = async (o: AdminOrg) => {
    if (!o.owner_id) return;
    const ok = await act(() => api(`/admin/users/${o.owner_id}`, { method: "PATCH", body: { is_disabled: !o.owner_disabled } }), o.owner_disabled ? "User enabled" : "User disabled");
    if (ok) mutate();
  };

  return (
    <div className="space-y-4">
      <form
        className="flex max-w-md gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(q.trim());
        }}
      >
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by company or e-mail" aria-label="Search organizations" />
        <Button type="submit" variant="secondary">
          <Search /> Search
        </Button>
      </form>
      {error && <ErrorState message={error.message} onRetry={() => mutate()} />}
      <Card>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Organization</TableHead>
              <TableHead>Plan</TableHead>
              <TableHead>Paid until</TableHead>
              <TableHead>Domains</TableHead>
              <TableHead>Assessments</TableHead>
              <TableHead>Created</TableHead>
              <TableHead className="text-right">
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(data ?? []).map((o) => (
              <TableRow key={o.id}>
                <TableCell>
                  <p className="font-medium">{o.name}</p>
                  <p className="text-xs text-muted-foreground">
                    {o.owner_email} {o.owner_disabled && <Badge variant="danger">disabled</Badge>}
                  </p>
                </TableCell>
                <TableCell>
                  <span className="capitalize">{o.plan_code}</span>
                  <p className="text-xs text-muted-foreground">{o.subscription_status}</p>
                </TableCell>
                <TableCell className="whitespace-nowrap text-muted-foreground">{formatDate(o.current_period_end)}</TableCell>
                <TableCell className="tabular">{o.domains}</TableCell>
                <TableCell className="tabular">{o.scans}</TableCell>
                <TableCell className="whitespace-nowrap text-muted-foreground">{formatDate(o.created_at)}</TableCell>
                <TableCell className="space-x-1 whitespace-nowrap text-right">
                  <Button size="sm" variant="ghost" onClick={() => open(o)}>
                    Edit plan
                  </Button>
                  {o.owner_id && (
                    <Button size="sm" variant="ghost" onClick={() => toggleUser(o)}>
                      {o.owner_disabled ? "Enable owner" : "Disable owner"}
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
      <Dialog open={editing !== null} onOpenChange={(v) => !v && setEditing(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Subscription for {editing?.name}</DialogTitle>
          </DialogHeader>
          <div className="grid gap-4">
            <div className="space-y-1.5">
              <Label>Plan</Label>
              <Select value={form.plan_code} onValueChange={(v) => setForm((f) => ({ ...f, plan_code: v }))}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {plans.map((p) => (
                    <SelectItem key={p.code} value={p.code}>
                      {p.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Status</Label>
              <Select value={form.subscription_status} onValueChange={(v) => setForm((f) => ({ ...f, subscription_status: v }))}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {["active", "trialing", "past_due", "canceled"].map((s) => (
                    <SelectItem key={s} value={s}>
                      {s}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="period-end">Paid until</Label>
              <Input id="period-end" type="date" value={form.current_period_end} onChange={(e) => setForm((f) => ({ ...f, current_period_end: e.target.value }))} />
            </div>
          </div>
          <DialogFooter>
            <Button onClick={save} disabled={busy}>
              {busy && <Loader2 className="animate-spin" />}
              Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function BillingRequests() {
  const [status, setStatus] = useState("pending");
  const { data, mutate } = useApi<BillingRequest[]>(`/admin/billing-requests${status === "all" ? "" : `?status=${status}`}`);
  const [deciding, setDeciding] = useState<{ req: BillingRequest; approve: boolean } | null>(null);
  const [note, setNote] = useState("");
  const [invoice, setInvoice] = useState("");
  const decide = async () => {
    if (!deciding) return;
    const ok = await act(
      () => api(`/admin/billing-requests/${deciding.req.id}/${deciding.approve ? "approve" : "reject"}`, { method: "POST", body: { note, invoice_number: invoice || null } }),
      deciding.approve ? "Plan activated" : "Request rejected",
    );
    if (ok) {
      setDeciding(null);
      setNote("");
      setInvoice("");
      mutate();
    }
  };
  return (
    <div className="space-y-4">
      <Select value={status} onValueChange={setStatus}>
        <SelectTrigger className="h-8 w-44" aria-label="Status">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {["pending", "approved", "rejected", "canceled", "all"].map((s) => (
            <SelectItem key={s} value={s}>
              {s}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Card>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Requested</TableHead>
              <TableHead>Organization</TableHead>
              <TableHead>Plan</TableHead>
              <TableHead>Amount</TableHead>
              <TableHead>Invoice to</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="text-right">
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(data ?? []).length === 0 && (
              <TableRow>
                <TableCell colSpan={7} className="text-muted-foreground">
                  Nothing here.
                </TableCell>
              </TableRow>
            )}
            {(data ?? []).map((r) => (
              <TableRow key={r.id}>
                <TableCell className="whitespace-nowrap text-muted-foreground">{formatDateTime(r.created_at)}</TableCell>
                <TableCell className="font-medium">{r.organization}</TableCell>
                <TableCell className="capitalize">
                  {r.plan_code}, {r.billing_cycle}
                </TableCell>
                <TableCell className="tabular">{formatMoney(r.amount, r.currency)}</TableCell>
                <TableCell className="text-sm">
                  {r.company_name || "—"}
                  {r.tax_id && <p className="text-xs text-muted-foreground">VÖEN {r.tax_id}</p>}
                </TableCell>
                <TableCell>
                  <Badge variant={r.status === "approved" ? "ok" : r.status === "pending" ? "warn" : "outline"}>{r.status}</Badge>
                </TableCell>
                <TableCell className="space-x-1 whitespace-nowrap text-right">
                  {r.status === "pending" && (
                    <>
                      <Button size="sm" onClick={() => setDeciding({ req: r, approve: true })}>
                        Payment received
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => setDeciding({ req: r, approve: false })}>
                        Reject
                      </Button>
                    </>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
      <Dialog open={deciding !== null} onOpenChange={(v) => !v && setDeciding(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{deciding?.approve ? "Confirm payment and activate the plan" : "Reject this request"}</DialogTitle>
          </DialogHeader>
          {deciding?.approve && (
            <div className="space-y-1.5">
              <Label htmlFor="invoice">Invoice number</Label>
              <Input id="invoice" maxLength={64} value={invoice} onChange={(e) => setInvoice(e.target.value)} />
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="note">Internal note</Label>
            <Textarea id="note" rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          <DialogFooter>
            <Button variant={deciding?.approve ? "default" : "destructive"} onClick={decide}>
              {deciding?.approve ? "Activate plan" : "Reject"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function Tickets() {
  const { data, mutate } = useApi<Ticket[]>("/admin/support-tickets");
  const [open, setOpen] = useState<string | null>(null);
  const setStatus = async (t: Ticket, status: Ticket["status"]) => {
    const ok = await act(() => api(`/admin/support-tickets/${t.id}`, { method: "PATCH", body: { status } }), "Ticket updated");
    if (ok) mutate();
  };
  return (
    <Card>
      <ul className="divide-y">
        {(data ?? []).length === 0 && <li className="px-5 py-4 text-sm text-muted-foreground">No tickets.</li>}
        {(data ?? []).map((t) => (
          <li key={t.id} className="px-5 py-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <button className="min-w-0 text-left" onClick={() => setOpen(open === t.id ? null : t.id)} aria-expanded={open === t.id}>
                <p className="font-medium">{t.subject}</p>
                <p className="text-xs text-muted-foreground">
                  {t.name}, {t.email}
                  {t.company && `, ${t.company}`}. {formatDateTime(t.created_at)}
                </p>
              </button>
              <div className="flex items-center gap-2">
                {t.priority === "high" && <Badge variant="warn">Priority</Badge>}
                <Select value={t.status} onValueChange={(v) => setStatus(t, v as Ticket["status"])}>
                  <SelectTrigger className="h-8 w-36" aria-label="Ticket status">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="open">Open</SelectItem>
                    <SelectItem value="in_progress">In progress</SelectItem>
                    <SelectItem value="closed">Closed</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            {open === t.id && <p className="mt-3 whitespace-pre-wrap rounded-md border bg-secondary/40 p-3 text-sm">{t.message}</p>}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function PlansEditor({ plans, onSaved }: { plans: Plan[]; onSaved: () => void }) {
  const [editing, setEditing] = useState<Plan | null>(null);
  const [draft, setDraft] = useState<Record<string, string | boolean>>({});
  const open = (p: Plan) => {
    setEditing(p);
    setDraft({
      name: p.name,
      description: p.description,
      price_monthly: p.price_monthly,
      price_yearly: p.price_yearly,
      max_domains: String(p.max_domains),
      manual_scans_per_month: String(p.manual_scans_per_month),
      min_monitoring_interval_hours: String(p.min_monitoring_interval_hours),
      history_retention_days: String(p.history_retention_days),
      monitoring_enabled: p.monitoring_enabled,
      email_notifications: p.email_notifications,
      history_comparison: p.history_comparison,
      priority_support: p.priority_support,
      detailed: p.report_level === "detailed",
      is_active: p.is_active ?? true,
      features: p.features.join("\n"),
    });
  };
  const save = async () => {
    if (!editing) return;
    const d = draft;
    const body = {
      name: d.name, description: d.description, price_monthly: d.price_monthly, price_yearly: d.price_yearly,
      max_domains: Number(d.max_domains), manual_scans_per_month: Number(d.manual_scans_per_month),
      min_monitoring_interval_hours: Number(d.min_monitoring_interval_hours), history_retention_days: Number(d.history_retention_days),
      monitoring_enabled: d.monitoring_enabled, email_notifications: d.email_notifications, history_comparison: d.history_comparison,
      priority_support: d.priority_support, report_level: d.detailed ? "detailed" : "basic", is_active: d.is_active,
      features: String(d.features).split("\n").map((s) => s.trim()).filter(Boolean),
    };
    const ok = await act(() => api(`/admin/plans/${editing.code}`, { method: "PATCH", body }), "Plan saved");
    if (ok) {
      setEditing(null);
      onSaved();
    }
  };
  const text = (k: string, label: string, type = "text") => (
    <div className="space-y-1.5">
      <Label htmlFor={`p-${k}`}>{label}</Label>
      <Input id={`p-${k}`} type={type} value={String(draft[k] ?? "")} onChange={(e) => setDraft((x) => ({ ...x, [k]: e.target.value }))} />
    </div>
  );
  const flag = (k: string, label: string) => (
    <label className="flex items-center justify-between gap-3 text-sm">
      {label}
      <Switch checked={Boolean(draft[k])} onCheckedChange={(v) => setDraft((x) => ({ ...x, [k]: v }))} />
    </label>
  );
  return (
    <>
      <Card>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Plan</TableHead>
              <TableHead>Monthly</TableHead>
              <TableHead>Yearly</TableHead>
              <TableHead>Domains</TableHead>
              <TableHead>Manual / month</TableHead>
              <TableHead>Monitoring</TableHead>
              <TableHead className="text-right">
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {plans.map((p) => (
              <TableRow key={p.code}>
                <TableCell className="font-medium">
                  {p.name} {p.is_active === false && <Badge variant="outline">inactive</Badge>}
                </TableCell>
                <TableCell className="tabular">{formatMoney(p.price_monthly, p.currency)}</TableCell>
                <TableCell className="tabular">{formatMoney(p.price_yearly, p.currency)}</TableCell>
                <TableCell className="tabular">{p.max_domains}</TableCell>
                <TableCell className="tabular">{p.manual_scans_per_month}</TableCell>
                <TableCell>{p.monitoring_enabled ? `every ${p.min_monitoring_interval_hours} h minimum` : "no"}</TableCell>
                <TableCell className="text-right">
                  <Button size="sm" variant="ghost" onClick={() => open(p)}>
                    Edit
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
      <p className="mt-3 text-sm text-muted-foreground">Changes apply immediately to all customers on the plan and to the public pricing page.</p>
      <Dialog open={editing !== null} onOpenChange={(v) => !v && setEditing(null)}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>Edit {editing?.name}</DialogTitle>
          </DialogHeader>
          <div className="grid gap-4 sm:grid-cols-2">
            {text("name", "Name")}
            {text("description", "Description")}
            {text("price_monthly", `Monthly price (${editing?.currency})`, "number")}
            {text("price_yearly", `Yearly price (${editing?.currency})`, "number")}
            {text("max_domains", "Domains", "number")}
            {text("manual_scans_per_month", "Manual assessments per month", "number")}
            {text("min_monitoring_interval_hours", "Shortest monitoring interval (hours)", "number")}
            {text("history_retention_days", "History kept (days)", "number")}
            <div className="space-y-3 sm:col-span-2">
              {flag("monitoring_enabled", "Scheduled monitoring")}
              {flag("email_notifications", "E-mail alerts")}
              {flag("detailed", "Detailed reports and previous-scan comparison")}
              {flag("history_comparison", "Compare any two assessments")}
              {flag("priority_support", "Priority support")}
              {flag("is_active", "Offered to customers")}
            </div>
            <div className="space-y-1.5 sm:col-span-2">
              <Label htmlFor="p-features">Feature list (one per line, shown on the pricing page)</Label>
              <Textarea id="p-features" rows={5} value={String(draft.features ?? "")} onChange={(e) => setDraft((x) => ({ ...x, features: e.target.value }))} />
            </div>
          </div>
          <DialogFooter>
            <Button onClick={save}>Save plan</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function AuditLog() {
  const [action, setAction] = useState("");
  const [filter, setFilter] = useState("");
  const { data } = useApi<AuditEntry[]>(`/admin/audit-logs?limit=200&action=${encodeURIComponent(filter)}`);
  return (
    <div className="space-y-4">
      <form className="flex max-w-md gap-2" onSubmit={(e) => { e.preventDefault(); setFilter(action.trim()); }}>
        <Input value={action} onChange={(e) => setAction(e.target.value)} placeholder="Filter by action, e.g. domain. or admin." aria-label="Filter by action" />
        <Button type="submit" variant="secondary">
          Filter
        </Button>
      </form>
      <Card>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Time</TableHead>
              <TableHead>Action</TableHead>
              <TableHead>Actor</TableHead>
              <TableHead>Target</TableHead>
              <TableHead>IP</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(data ?? []).map((a) => (
              <TableRow key={a.id}>
                <TableCell className="whitespace-nowrap text-muted-foreground">{formatDateTime(a.created_at)}</TableCell>
                <TableCell className="font-mono text-xs">{a.action}</TableCell>
                <TableCell className="text-sm">{a.actor_email ?? "system"}</TableCell>
                <TableCell className="text-xs text-muted-foreground">{a.target_type ? `${a.target_type} ${a.target_id?.slice(0, 8) ?? ""}` : "—"}</TableCell>
                <TableCell className="font-mono text-xs text-muted-foreground">{a.ip ?? "—"}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
    </div>
  );
}

function EmailLog() {
  const { data } = useApi<EmailLogEntry[]>("/admin/email-log?limit=200");
  return (
    <Card>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Time</TableHead>
            <TableHead>Recipient</TableHead>
            <TableHead>Template</TableHead>
            <TableHead>Status</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {(data ?? []).map((e) => (
            <TableRow key={e.id}>
              <TableCell className="whitespace-nowrap text-muted-foreground">{formatDateTime(e.created_at)}</TableCell>
              <TableCell className="text-sm">
                {e.recipient}
                <p className="truncate text-xs text-muted-foreground">{e.subject}</p>
              </TableCell>
              <TableCell className="font-mono text-xs">{e.template}</TableCell>
              <TableCell>
                <Badge variant={e.status === "sent" ? "ok" : e.status === "failed" ? "danger" : "outline"}>{e.status}</Badge>
                {e.error && <p className="mt-1 text-xs text-muted-foreground">{e.error}</p>}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}

export default function AdminPage() {
  const { me } = useMe();
  const { data: plans, mutate: mutatePlans } = useApi<Plan[]>(me?.user.is_platform_admin ? "/admin/plans" : null);
  if (!me) return <PageSkeleton />;
  if (!me.user.is_platform_admin) return <ErrorState message="Not found." />;
  return (
    <>
      <PageHeader title="Administration" description="Platform analytics, customers, payments and support. Every change here is written to the audit log." />
      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="customers">Customers</TabsTrigger>
          <TabsTrigger value="billing">Upgrade requests</TabsTrigger>
          <TabsTrigger value="support">Support</TabsTrigger>
          <TabsTrigger value="plans">Plans and pricing</TabsTrigger>
          <TabsTrigger value="audit">Audit log</TabsTrigger>
          <TabsTrigger value="email">E-mail log</TabsTrigger>
        </TabsList>
        <TabsContent value="overview">
          <Overview />
        </TabsContent>
        <TabsContent value="customers">
          <Customers plans={plans ?? []} />
        </TabsContent>
        <TabsContent value="billing">
          <BillingRequests />
        </TabsContent>
        <TabsContent value="support">
          <Tickets />
        </TabsContent>
        <TabsContent value="plans">
          <PlansEditor plans={plans ?? []} onSaved={() => mutatePlans()} />
        </TabsContent>
        <TabsContent value="audit">
          <AuditLog />
        </TabsContent>
        <TabsContent value="email">
          <EmailLog />
        </TabsContent>
      </Tabs>
    </>
  );
}
