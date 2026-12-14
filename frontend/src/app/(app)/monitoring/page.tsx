"use client";

import Link from "next/link";
import { Bell, Info, Lock, MailX } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/app/states";
import { useMe } from "@/components/app/me-context";
import { NotificationSettings } from "@/components/app/notification-settings";
import { MonitoringControls } from "@/components/domains/monitoring-settings";
import { useApi } from "@/lib/api";
import type { Domain, Notification } from "@/lib/types";
import { formatDateTime, formatRelative } from "@/lib/format";

const KIND_LABEL: Record<string, string> = { changes: "Security change", certificate: "Certificate", completed: "Assessment completed" };
const EMAIL_STATUS: Record<string, { label: string; variant: "ok" | "outline" | "warn" | "danger" }> = {
  sent: { label: "E-mailed", variant: "ok" },
  plan_excludes_email: { label: "Not e-mailed (plan)", variant: "outline" },
  no_recipients: { label: "No recipients", variant: "outline" },
  smtp_not_configured: { label: "E-mail not configured", variant: "warn" },
  partial_failure: { label: "Partly delivered", variant: "warn" },
  failed: { label: "Delivery failed", variant: "danger" },
  pending: { label: "Pending", variant: "outline" },
};

export default function MonitoringPage() {
  const { me } = useMe();
  const { data: domains, error, isLoading, mutate } = useApi<Domain[]>("/domains");
  const { data: alerts } = useApi<Notification[]>("/notifications?limit=50");
  if (isLoading || !me) return <PageSkeleton />;
  if (error || !domains) return <ErrorState message={error?.message ?? "Unknown error"} onRetry={() => mutate()} />;

  const update = (d: Domain) => mutate(domains.map((x) => (x.id === d.id ? { ...x, ...d } : x)), { revalidate: false });

  return (
    <>
      <PageHeader
        title="Monitoring"
        description="CyberGuard re-assesses verified domains on a schedule, compares each result with the previous one and alerts you about important changes."
      />

      {!me.plan.monitoring_enabled && (
        <Alert variant="info" className="mb-6">
          <Lock />
          <div>
            <AlertTitle>Scheduled monitoring is not part of the {me.plan.name} plan</AlertTitle>
            <AlertDescription>
              Business re-checks up to 5 domains daily or weekly with e-mail alerts. Pro checks up to 20 domains as often as every 6 hours.{" "}
              <Link href="/billing" className="text-link hover:underline">
                Compare plans
              </Link>
            </AlertDescription>
          </div>
        </Alert>
      )}
      {me.plan.email_notifications && !me.smtp_configured && (
        <Alert variant="warning" className="mb-6">
          <MailX />
          <div>
            <AlertTitle>E-mail delivery is not configured on this server</AlertTitle>
            <AlertDescription>Alerts are recorded below but cannot be e-mailed until SMTP settings are added to the API configuration.</AlertDescription>
          </div>
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Schedules</CardTitle>
              <CardDescription>Only domains with verified ownership can be monitored.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="px-0 pb-1 pt-3">
            {domains.length === 0 ? (
              <p className="px-5 pb-4 text-sm text-muted-foreground">
                <Link href="/domains" className="text-link hover:underline">
                  Add a domain
                </Link>{" "}
                to set up monitoring.
              </p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead>Domain</TableHead>
                    <TableHead>Schedule</TableHead>
                    <TableHead>Next run</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {domains.map((d) => (
                    <TableRow key={d.id}>
                      <TableCell>
                        <Link href={`/domains/${d.id}`} className="font-medium hover:text-link hover:underline">
                          {d.hostname}
                        </Link>
                        <p className="text-xs text-muted-foreground">{d.verified ? "Verified" : "Not verified"}</p>
                      </TableCell>
                      <TableCell>
                        <MonitoringControls domain={d} plan={me.plan} onChange={update} compact />
                      </TableCell>
                      <TableCell className="text-sm text-muted-foreground">
                        {d.monitoring_enabled ? (
                          <span title={formatDateTime(d.next_scan_at)}>{formatRelative(d.next_scan_at)}</span>
                        ) : (
                          "—"
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Alerts</CardTitle>
              <CardDescription>What should trigger an alert</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="pt-4">
            <NotificationSettings />
          </CardContent>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>Recent alerts</CardTitle>
        </CardHeader>
        <CardContent className="px-0 pb-1 pt-3">
          {!alerts || alerts.length === 0 ? (
            <div className="px-5 pb-5">
              <EmptyState icon={Bell} title="No alerts yet">
                Alerts appear when a scheduled or manual assessment finds a new serious issue, a score drop or an expiring certificate.
              </EmptyState>
            </div>
          ) : (
            <ul className="divide-y">
              {alerts.map((a) => {
                const status = EMAIL_STATUS[a.email_status] ?? { label: a.email_status, variant: "outline" as const };
                return (
                  <li key={a.id} className="flex flex-wrap items-start gap-x-4 gap-y-1 px-5 py-3.5">
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium">
                        {a.scan_id ? (
                          <Link href={`/scans/${a.scan_id}`} className="hover:text-link hover:underline">
                            {a.title}
                          </Link>
                        ) : (
                          a.title
                        )}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {KIND_LABEL[a.kind] ?? a.kind}, {formatDateTime(a.created_at)}
                      </p>
                    </div>
                    <Badge variant={status.variant}>{status.label}</Badge>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>

      <p className="mt-6 flex items-start gap-2 text-xs text-muted-foreground">
        <Info className="mt-0.5 size-3.5 shrink-0" />
        CyberGuard never assesses the same website twice within a short cooldown, whoever asks, so monitoring cannot flood a site.
      </p>
    </>
  );
}
