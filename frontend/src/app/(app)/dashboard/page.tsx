"use client";

import Link from "next/link";
import { CircleCheck, Globe, ShieldCheck } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PageHeader } from "@/components/app/page-header";
import { ErrorState, PageSkeleton } from "@/components/app/states";
import { ScoreDial, ScorePill } from "@/components/security/score-dial";
import { SeverityStrip } from "@/components/security/severity-strip";
import { SeverityBadge } from "@/components/security/severity";
import { RichText } from "@/components/security/rich-text";
import { ScoreHistoryChart } from "@/components/charts/score-history-chart";
import { AddDomainDialog } from "@/components/domains/add-domain-dialog";
import { ScanStatusLabel } from "@/components/domains/scan-status";
import { useApi } from "@/lib/api";
import type { Dashboard } from "@/lib/types";
import { formatDateTime, formatDelta, formatInterval, formatRelative, pluralize } from "@/lib/format";
import { scoreTone, TONE_LABEL } from "@/lib/score";

function Onboarding() {
  const steps = [
    { title: "Add your domain", text: "Enter the domain your business uses for its website and e-mail, and confirm you are authorized to assess it." },
    { title: "Run the first assessment", text: "CyberGuard checks HTTPS, the certificate, security headers, DNS and e-mail spoofing protection. It takes about a minute." },
    { title: "Fix the most important issues", text: "Every issue comes with an explanation and step-by-step instructions. Start with Critical and High." },
    { title: "Verify ownership and turn on monitoring", text: "Add one DNS record to prove ownership. Paid plans then re-check automatically and e-mail you about changes." },
  ];
  return (
    <Card>
      <CardContent className="grid gap-8 p-6 md:grid-cols-[1fr_1.2fr] md:p-8">
        <div>
          <ShieldCheck className="mb-4 size-7 text-[#8db4ff]" />
          <h2 className="text-xl font-semibold">Start with one domain</h2>
          <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
            Your overview fills in after the first assessment: an overall score, open issues by severity, and a short list of what to fix
            first.
          </p>
          <div className="mt-6">
            <AddDomainDialog />
          </div>
        </div>
        <ol className="space-y-5">
          {steps.map((s, i) => (
            <li key={s.title} className="flex gap-4">
              <span className="tabular flex size-7 shrink-0 items-center justify-center rounded-full border border-border-strong text-sm font-medium text-muted-foreground">
                {i + 1}
              </span>
              <div>
                <p className="font-medium">{s.title}</p>
                <p className="mt-0.5 text-sm text-muted-foreground">{s.text}</p>
              </div>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}

export default function DashboardPage() {
  const { data, error, isLoading, mutate } = useApi<Dashboard>("/dashboard", {
    refreshInterval: (d) => (d?.recent_scans.some((s) => s.status === "queued" || s.status === "running") ? 4000 : 0),
  });

  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error?.message ?? "Unknown error"} onRetry={() => mutate()} />;

  const header = (
    <PageHeader title="Overview" description="Security posture across all of your domains, based on the latest completed assessment of each." actions={<AddDomainDialog />} />
  );

  if (data.domains_total === 0) {
    return (
      <>
        {header}
        <Onboarding />
      </>
    );
  }

  const issues = data.open_issues;
  const totalOpen = (issues.critical ?? 0) + (issues.high ?? 0) + (issues.medium ?? 0) + (issues.low ?? 0);
  const tone = data.overall_score !== null ? scoreTone(data.overall_score) : null;

  return (
    <>
      {header}

      <Card className="mb-6">
        <div className="grid gap-6 p-5 md:grid-cols-[220px_1fr] md:gap-8 md:p-6">
          <div className="flex flex-col items-center justify-center">
            <ScoreDial score={data.overall_score} size={200} />
            <p className="mt-1 text-center text-xs text-muted-foreground">
              {data.overall_score === null
                ? "Run an assessment to get a score"
                : `${TONE_LABEL[tone!]}, average of ${pluralize(data.domains.filter((d) => d.latest_scan?.score !== null).length, "domain")}`}
            </p>
          </div>
          <div className="flex flex-col justify-between gap-5">
            <div>
              <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
                <h2 className="text-[15px] font-semibold">Open issues</h2>
                <span className="text-sm text-muted-foreground">{totalOpen === 0 ? "None open" : pluralize(totalOpen, "issue")} across your domains</span>
              </div>
              <SeverityStrip counts={issues} />
            </div>
            <dl className="grid grid-cols-3 gap-4 border-t pt-4 text-sm">
              <div>
                <dt className="text-muted-foreground">Domains</dt>
                <dd className="tabular mt-0.5 text-lg font-semibold">{data.domains_total}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Ownership verified</dt>
                <dd className="tabular mt-0.5 text-lg font-semibold">{data.domains_verified}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Monitored</dt>
                <dd className="tabular mt-0.5 text-lg font-semibold">{data.domains_monitored}</dd>
              </div>
            </dl>
            <p className="text-xs leading-relaxed text-subtle">
              The score reflects the checks CyberGuard can run from outside your network. A high score does not guarantee that a site is
              secure.
            </p>
          </div>
        </div>
      </Card>

      <div className="mb-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <div>
              <CardTitle>What to fix first</CardTitle>
              <CardDescription>Ordered by severity, then by how many points each fix recovers.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="px-0 pb-2">
            {data.recommended_actions.length === 0 ? (
              <div className="mx-5 mb-3 flex items-center gap-3 rounded-md border border-ok/30 bg-ok/[0.06] px-4 py-3 text-sm">
                <CircleCheck className="size-4 text-ok" />
                No open issues in the latest assessments. Keep monitoring on so you hear about changes.
              </div>
            ) : (
              <ul className="divide-y">
                {data.recommended_actions.map((a) => (
                  <li key={`${a.scan_id}-${a.key}`}>
                    <Link href={`/scans/${a.scan_id}/findings/${a.key}`} className="group flex items-start gap-3 px-5 py-3.5 hover:bg-accent/40 sm:gap-4">
                      <SeverityBadge severity={a.severity} label={a.severity_label} className="mt-0.5 w-[5.5rem] shrink-0 justify-start sm:w-24" />
                      <div className="min-w-0 flex-1">
                        <p className="font-medium group-hover:text-link">{a.title}</p>
                        {a.recommendation && <p className="mt-0.5 line-clamp-1 text-sm text-muted-foreground [overflow-wrap:anywhere]"><RichText text={a.recommendation} plain /></p>}
                        <p className="mt-1 truncate text-xs text-subtle sm:hidden">
                          {a.hostname}
                          {a.deduction > 0 && `, +${a.deduction} points when fixed`}
                        </p>
                      </div>
                      <div className="hidden shrink-0 text-right sm:block">
                        <p className="text-sm text-muted-foreground">{a.hostname}</p>
                        {a.deduction > 0 && <p className="tabular text-xs text-subtle">+{a.deduction} points when fixed</p>}
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Monitoring</CardTitle>
              <CardDescription>{data.plan.monitoring_enabled ? "Scheduled re-checks" : `Not included in the ${data.plan.name} plan`}</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href="/monitoring">Manage</Link>
            </Button>
          </CardHeader>
          <CardContent className="pt-3">
            <ul className="space-y-3">
              {data.monitoring.map((m) => (
                <li key={m.domain_id} className="flex items-start justify-between gap-3 text-sm">
                  <div className="min-w-0">
                    <p className="truncate font-medium">{m.hostname}</p>
                    <p className="text-xs text-muted-foreground">
                      {m.enabled ? `${formatInterval(m.interval_hours)}, next ${formatRelative(m.next_scan_at)}` : m.verified ? "Monitoring off" : "Ownership not verified"}
                    </p>
                  </div>
                  {m.enabled ? <Badge variant="ok">On</Badge> : <Badge variant="outline">Off</Badge>}
                </li>
              ))}
            </ul>
            {!data.plan.monitoring_enabled && (
              <Button asChild variant="secondary" size="sm" className="mt-5 w-full">
                <Link href="/billing">Compare plans</Link>
              </Button>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="mb-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <div>
              <CardTitle>Score history</CardTitle>
              <CardDescription>Completed assessments in the last 90 days</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <ScoreHistoryChart points={data.score_history} domains={data.domains.map((d) => ({ id: d.id, hostname: d.hostname }))} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Domains</CardTitle>
              <CardDescription>{pluralize(data.domains_total, "domain")}</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href="/domains">View all</Link>
            </Button>
          </CardHeader>
          <CardContent className="px-0 pb-2 pt-3">
            <ul className="divide-y">
              {data.domains.map((d) => (
                <li key={d.id}>
                  <Link href={`/domains/${d.id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-accent/40">
                    <div className="flex min-w-0 items-center gap-2.5">
                      <Globe className="size-4 shrink-0 text-muted-foreground" />
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium">{d.hostname}</p>
                        <p className="truncate text-xs text-muted-foreground">{d.verified ? "Verified" : "Not verified"}</p>
                      </div>
                    </div>
                    <ScorePill score={d.latest_scan?.status === "completed" ? d.latest_scan.score : d.last_score} grade={d.latest_scan?.grade} />
                  </Link>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent assessments</CardTitle>
          <Button asChild variant="ghost" size="sm">
            <Link href="/reports">All reports</Link>
          </Button>
        </CardHeader>
        <CardContent className="px-0 pb-1 pt-3">
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Domain</TableHead>
                <TableHead className="hidden sm:table-cell">Started</TableHead>
                <TableHead className="hidden sm:table-cell">Type</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Score</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.recent_scans.map((s) => (
                <TableRow key={s.id}>
                  <TableCell>
                    <Link href={`/scans/${s.id}`} className="font-medium hover:text-link hover:underline">
                      {s.hostname}
                    </Link>
                    <p className="mt-0.5 text-xs text-muted-foreground sm:hidden">{formatDateTime(s.created_at)}</p>
                  </TableCell>
                  <TableCell className="hidden whitespace-nowrap text-muted-foreground sm:table-cell">{formatDateTime(s.created_at)}</TableCell>
                  <TableCell className="hidden text-muted-foreground sm:table-cell">{s.trigger === "scheduled" ? "Scheduled" : "Manual"}</TableCell>
                  <TableCell>
                    <ScanStatusLabel status={s.status} />
                  </TableCell>
                  <TableCell className="text-right">
                    {s.status === "completed" ? (
                      <span className="inline-flex items-center gap-2">
                        {s.score_delta !== null && s.score_delta !== 0 && (
                          <span className={s.score_delta > 0 ? "text-xs text-ok" : "text-xs text-sev-high"}>{formatDelta(s.score_delta)}</span>
                        )}
                        <ScorePill score={s.score} grade={s.grade} />
                      </span>
                    ) : (
                      <span className="text-subtle">—</span>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </>
  );
}
