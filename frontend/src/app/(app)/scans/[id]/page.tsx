"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, CircleCheck, CircleX, Loader2, Lock } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PageHeader } from "@/components/app/page-header";
import { ErrorState, PageSkeleton } from "@/components/app/states";
import { ScanButton } from "@/components/domains/scan-button";
import { ScoreDial } from "@/components/security/score-dial";
import { ScoreLedger } from "@/components/security/score-ledger";
import { CategoryBars } from "@/components/security/category-bars";
import { KeyFacts } from "@/components/security/key-facts";
import { FindingRow } from "@/components/security/finding-row";
import { SeverityBadge } from "@/components/security/severity";
import { ReportDownload } from "@/components/security/report-download";
import { useApi } from "@/lib/api";
import type { Finding, Scan } from "@/lib/types";
import { formatDateTime, formatDelta, SEVERITY_ORDER } from "@/lib/format";

const RUNNING_STEPS = [
  "Public DNS records: addresses, name servers, CAA and DNSSEC",
  "E-mail protection: MX, SPF, DKIM and DMARC",
  "Website: HTTPS, redirects and security headers",
  "Certificate and TLS: validity, issuer and protocol versions",
];

function Elapsed({ since }: { since: string | null }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  if (!since) return null;
  const s = Math.max(0, Math.round((now - new Date(since).getTime()) / 1000));
  return <span className="tabular">{Math.floor(s / 60)}:{String(s % 60).padStart(2, "0")}</span>;
}

function sortIssues(list: Finding[]) {
  return [...list].sort((a, b) => SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity) || b.deduction - a.deduction);
}

export default function ScanPage() {
  const { id } = useParams<{ id: string }>();
  const { data: scan, error, isLoading, mutate } = useApi<Scan>(`/scans/${id}`, {
    refreshInterval: (s) => (s && (s.status === "queued" || s.status === "running") ? 3000 : 0),
  });

  const groups = useMemo(() => {
    const f = scan?.findings ?? [];
    return {
      issues: sortIssues(f.filter((x) => x.status === "fail")),
      info: f.filter((x) => x.status === "info"),
      passed: f.filter((x) => x.status === "pass"),
      notAssessed: f.filter((x) => x.status === "not_assessed"),
    };
  }, [scan]);

  if (isLoading) return <PageSkeleton />;
  if (error || !scan) return <ErrorState message={error?.message ?? "Unknown error"} onRetry={() => mutate()} />;

  const back = (
    <Link href={scan.domain ? `/domains/${scan.domain.id}` : "/domains"} className="mb-2 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
      <ArrowLeft className="size-4" /> {scan.hostname}
    </Link>
  );

  if (scan.status === "queued" || scan.status === "running") {
    return (
      <>
        <PageHeader title={`Assessing ${scan.hostname}`} description="Results appear here automatically. You can leave this page; the assessment continues.">
          {back}
        </PageHeader>
        <Card>
          <CardContent className="flex flex-col gap-6 p-6 md:flex-row md:items-start">
            <div className="flex items-center gap-3">
              <Loader2 className="size-6 animate-spin text-[#8db4ff]" />
              <div>
                <p className="font-medium">{scan.status === "queued" ? "Waiting for a worker" : "Running checks"}</p>
                <p className="text-sm text-muted-foreground">
                  Elapsed <Elapsed since={scan.started_at ?? scan.created_at} />. Most assessments finish within two minutes.
                </p>
              </div>
            </div>
            <ul className="space-y-2 text-sm text-muted-foreground md:ml-auto md:max-w-md">
              {RUNNING_STEPS.map((s) => (
                <li key={s} className="flex gap-2">
                  <span className="mt-2 size-1.5 shrink-0 rounded-full bg-[#4f8cff]" aria-hidden />
                  {s}
                </li>
              ))}
              {scan.profile === "extended" && (
                <li className="flex gap-2">
                  <span className="mt-2 size-1.5 shrink-0 rounded-full bg-[#4f8cff]" aria-hidden />
                  Extended checks for verified domains: exposed .git and .env files, DNS zone transfer
                </li>
              )}
            </ul>
          </CardContent>
        </Card>
      </>
    );
  }

  if (scan.status === "failed") {
    return (
      <>
        <PageHeader title={`Assessment of ${scan.hostname} failed`} actions={<ScanButton domainId={scan.domain_id} label="Try again" />}>
          {back}
        </PageHeader>
        <Alert variant="danger">
          <CircleX />
          <div>
            <AlertTitle>The assessment could not be completed</AlertTitle>
            <AlertDescription>{scan.error || "An unexpected error occurred."} Failed assessments do not count towards your monthly limit.</AlertDescription>
          </div>
        </Alert>
      </>
    );
  }

  const comparison = scan.comparison;
  const score = scan.score ?? 0;

  return (
    <>
      <PageHeader
        title={scan.hostname}
        description={
          <>
            Assessed {formatDateTime(scan.finished_at)}. {scan.profile === "extended" ? "Extended checks (verified domain)." : "Baseline checks."}{" "}
            {scan.trigger === "scheduled" ? "Scheduled run." : "Manual run."}
          </>
        }
        actions={
          <>
            <ReportDownload scanId={scan.id} />
            <ScanButton domainId={scan.domain_id} variant="secondary" label="Run again" />
          </>
        }
      >
        {back}
      </PageHeader>

      <Card className="mb-6">
        <div className="grid gap-8 p-5 md:p-6 lg:grid-cols-[240px_1fr]">
          <div className="flex flex-col items-center">
            <ScoreDial score={scan.score} grade={scan.grade} size={220} />
            {comparison && comparison.score_delta !== null && (
              <p className="mt-2 text-sm text-muted-foreground">
                <span className={comparison.score_delta > 0 ? "text-ok" : comparison.score_delta < 0 ? "text-sev-high" : ""}>{formatDelta(comparison.score_delta)}</span>{" "}
                since the previous assessment
              </p>
            )}
          </div>
          <div>
            <h2 className="mb-1 text-[15px] font-semibold">How this score was calculated</h2>
            <p className="mb-3 text-sm text-muted-foreground">
              Every assessment starts at 100. Each issue found deducts a fixed number of points for its severity.
            </p>
            <ScoreLedger breakdown={scan.score_breakdown} score={score} grade={scan.grade} scanId={scan.id} />
          </div>
        </div>
        <p className="border-t px-5 py-3 text-xs leading-relaxed text-subtle md:px-6">
          This score covers what can be observed from the public internet at the time of the assessment. It does not guarantee that the
          website, its software or your internal systems are secure.
        </p>
      </Card>

      <div className="mb-6 grid items-start gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Score by area</CardTitle>
          </CardHeader>
          <CardContent>
            <CategoryBars categories={scan.score_breakdown.categories} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>At a glance</CardTitle>
          </CardHeader>
          <CardContent className="pt-2">
            <KeyFacts summary={scan.summary} />
          </CardContent>
        </Card>
      </div>

      <Card className="mb-6">
        <CardHeader>
          <div>
            <CardTitle>Changes since the previous assessment</CardTitle>
            {comparison && comparison.previous_score !== null && (
              <CardDescription>
                Previous score {comparison.previous_score}, now {scan.score}.
                {scan.previous_scan_id && (
                  <>
                    {" "}
                    <Link href={`/scans/${scan.previous_scan_id}`} className="text-link hover:underline">
                      Open previous assessment
                    </Link>
                  </>
                )}
              </CardDescription>
            )}
          </div>
        </CardHeader>
        <CardContent className="pt-3">
          {scan.comparison_locked ? (
            <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
              <Lock className="size-4" />
              Comparisons with earlier assessments are part of the Business and Pro plans.
              <Button asChild variant="link" size="sm">
                <Link href="/billing">Compare plans</Link>
              </Button>
            </div>
          ) : !comparison || comparison.previous_score === null ? (
            <p className="text-sm text-muted-foreground">This is the first completed assessment of this domain, so there is nothing to compare yet.</p>
          ) : comparison.new_issues.length === 0 && comparison.resolved_issues.length === 0 ? (
            <p className="text-sm text-muted-foreground">No issues appeared or were resolved.</p>
          ) : (
            <div className="grid gap-6 md:grid-cols-2">
              <div>
                <h3 className="mb-2 text-sm font-medium">New issues ({comparison.new_issues.length})</h3>
                {comparison.new_issues.length === 0 ? (
                  <p className="text-sm text-muted-foreground">None.</p>
                ) : (
                  <ul className="space-y-2">
                    {comparison.new_issues.map((i) => (
                      <li key={i.key} className="flex items-start gap-2 text-sm">
                        <SeverityBadge severity={i.severity} label={i.severity_label} />
                        <Link href={`/scans/${scan.id}/findings/${i.key}`} className="hover:text-link hover:underline">
                          {i.title}
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div>
                <h3 className="mb-2 text-sm font-medium">Resolved ({comparison.resolved_issues.length})</h3>
                {comparison.resolved_issues.length === 0 ? (
                  <p className="text-sm text-muted-foreground">None.</p>
                ) : (
                  <ul className="space-y-2">
                    {comparison.resolved_issues.map((i) => (
                      <li key={i.key} className="flex items-start gap-2 text-sm">
                        <CircleCheck className="mt-0.5 size-4 shrink-0 text-ok" />
                        <span>{i.title}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <Tabs defaultValue="issues">
          <div className="px-5 pt-3">
            <TabsList>
              <TabsTrigger value="issues">
                Issues <Badge variant="outline">{groups.issues.length}</Badge>
              </TabsTrigger>
              <TabsTrigger value="info">
                Informational <Badge variant="outline">{groups.info.length}</Badge>
              </TabsTrigger>
              <TabsTrigger value="passed">
                Passed <Badge variant="outline">{groups.passed.length}</Badge>
              </TabsTrigger>
              {groups.notAssessed.length > 0 && (
                <TabsTrigger value="na">
                  Not assessed <Badge variant="outline">{groups.notAssessed.length}</Badge>
                </TabsTrigger>
              )}
            </TabsList>
          </div>
          {(
            [
              ["issues", groups.issues, "No issues were found in the checks that could be assessed."],
              ["info", groups.info, "No informational notes."],
              ["passed", groups.passed, "No checks passed."],
              ["na", groups.notAssessed, ""],
            ] as const
          ).map(([value, list, empty]) => (
            <TabsContent key={value} value={value} className="pt-0">
              {value === "na" && (
                <p className="border-b px-5 py-3 text-sm text-muted-foreground">
                  These checks could not be run, for example because the site was unreachable. They do not affect the score.
                </p>
              )}
              {list.length === 0 ? (
                <p className="px-5 py-6 text-sm text-muted-foreground">{empty}</p>
              ) : (
                <ul className="divide-y">
                  {list.map((f) => (
                    <FindingRow key={f.id} finding={f} scanId={scan.id} />
                  ))}
                </ul>
              )}
            </TabsContent>
          ))}
        </Tabs>
      </Card>
    </>
  );
}
