"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ArrowRight, FileText, GitCompare, Lock } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/app/states";
import { useMe } from "@/components/app/me-context";
import { ScorePill } from "@/components/security/score-dial";
import { SeverityBadge, StatusBadge } from "@/components/security/severity";
import { ReportDownload } from "@/components/security/report-download";
import { useApi } from "@/lib/api";
import type { CompareResult, Domain, ScanBrief } from "@/lib/types";
import { formatDateTime, formatDelta } from "@/lib/format";

const PAGE = 25;

function Compare({ scans }: { scans: ScanBrief[] }) {
  const completed = scans.filter((s) => s.status === "completed");
  const [a, setA] = useState<string>("");
  const [b, setB] = useState<string>("");
  const first = completed.find((s) => s.id === a);
  const sameDomain = completed.filter((s) => !first || s.domain_id === first.domain_id);
  const ready = a && b && a !== b;
  const { data, error, isLoading } = useApi<CompareResult>(ready ? `/scans/compare?a=${a}&b=${b}` : null);
  const changed = data?.checks.filter((c) => c.changed) ?? [];

  return (
    <div className="space-y-5">
      <div className="grid gap-3 md:grid-cols-[1fr_auto_1fr] md:items-end">
        <div className="space-y-1.5">
          <p className="text-sm">Earlier assessment</p>
          <Select value={a} onValueChange={(v) => { setA(v); setB(""); }}>
            <SelectTrigger aria-label="Earlier assessment">
              <SelectValue placeholder="Choose an assessment" />
            </SelectTrigger>
            <SelectContent>
              {completed.map((s) => (
                <SelectItem key={s.id} value={s.id}>
                  {s.hostname}, {formatDateTime(s.finished_at)} ({s.score})
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <ArrowRight className="mx-auto hidden size-4 text-muted-foreground md:mb-2.5 md:block" />
        <div className="space-y-1.5">
          <p className="text-sm">Later assessment</p>
          <Select value={b} onValueChange={setB} disabled={!a}>
            <SelectTrigger aria-label="Later assessment">
              <SelectValue placeholder={a ? "Choose an assessment of the same domain" : "Choose the earlier one first"} />
            </SelectTrigger>
            <SelectContent>
              {sameDomain.filter((s) => s.id !== a).map((s) => (
                <SelectItem key={s.id} value={s.id}>
                  {formatDateTime(s.finished_at)} ({s.score})
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>
      {error && <p className="text-sm text-sev-critical">{error.message}</p>}
      {isLoading && <p className="text-sm text-muted-foreground">Comparing…</p>}
      {data && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-md border bg-secondary/40 px-4 py-3 text-sm">
            <span>
              Score <span className="tabular font-semibold">{data.older.score}</span> to <span className="tabular font-semibold">{data.newer.score}</span>{" "}
              <span className="text-muted-foreground">({formatDelta(data.summary.score_delta)})</span>
            </span>
            <span>{data.summary.new_issues.length} new issues</span>
            <span>{data.summary.resolved_issues.length} resolved</span>
            <span className="text-muted-foreground">{changed.length} checks changed</span>
          </div>
          {changed.length === 0 ? (
            <p className="text-sm text-muted-foreground">Every check returned the same result in both assessments.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Check</TableHead>
                  <TableHead>{formatDateTime(data.older.finished_at)}</TableHead>
                  <TableHead>{formatDateTime(data.newer.finished_at)}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {changed.map((c) => (
                  <TableRow key={c.check}>
                    <TableCell className="font-medium">{c.check_name}</TableCell>
                    {[c.before, c.after].map((side, i) => (
                      <TableCell key={i}>
                        {side ? (
                          <div className="flex items-start gap-2">
                            {side.status === "fail" ? <SeverityBadge severity={side.severity} /> : <StatusBadge status={side.status} label={side.status_label} />}
                            <span className="text-sm text-muted-foreground">{side.title}</span>
                          </div>
                        ) : (
                          <span className="text-subtle">Not run</span>
                        )}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </div>
      )}
    </div>
  );
}

export default function ReportsPage() {
  const { me } = useMe();
  const [domainId, setDomainId] = useState<string>("all");
  const [offset, setOffset] = useState(0);
  const { data: domains } = useApi<Domain[]>("/domains");
  const query = `/scans?limit=${PAGE}&offset=${offset}${domainId !== "all" ? `&domain_id=${domainId}` : ""}`;
  const { data, error, isLoading, mutate } = useApi<{ items: ScanBrief[]; has_more: boolean }>(query, { keepPreviousData: true });
  const { data: forCompare } = useApi<{ items: ScanBrief[]; has_more: boolean }>(me?.plan.history_comparison ? "/scans?limit=200&status=completed" : null);
  const retention = me?.plan.history_retention_days;
  const items = useMemo(() => data?.items ?? [], [data]);

  if (isLoading && !data) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error?.message ?? "Unknown error"} onRetry={() => mutate()} />;

  return (
    <>
      <PageHeader
        title="Reports"
        description={
          <>
            Every assessment, with a PDF report in English or Azerbaijani.
            {retention ? ` Your plan keeps history for ${retention} days.` : ""}
          </>
        }
        actions={
          domains && domains.length > 1 ? (
            <Select value={domainId} onValueChange={(v) => { setDomainId(v); setOffset(0); }}>
              <SelectTrigger className="w-56" aria-label="Filter by domain">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All domains</SelectItem>
                {domains.map((d) => (
                  <SelectItem key={d.id} value={d.id}>
                    {d.hostname}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : undefined
        }
      />

      <Card className="mb-6">
        {items.length === 0 ? (
          <CardContent>
            <EmptyState icon={FileText} title="No assessments yet">
              Reports appear here after your first assessment.{" "}
              <Link href="/domains" className="text-link hover:underline">
                Go to domains
              </Link>
            </EmptyState>
          </CardContent>
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Assessed</TableHead>
                  <TableHead>Domain</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Score</TableHead>
                  <TableHead>Change</TableHead>
                  <TableHead className="text-right">Report</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell className="whitespace-nowrap">
                      <Link href={`/scans/${s.id}`} className="hover:text-link hover:underline">
                        {formatDateTime(s.finished_at ?? s.created_at)}
                      </Link>
                    </TableCell>
                    <TableCell className="font-medium">{s.hostname}</TableCell>
                    <TableCell className="text-muted-foreground">
                      {s.trigger === "scheduled" ? "Scheduled" : "Manual"}, {s.profile === "extended" ? "extended" : "baseline"}
                    </TableCell>
                    <TableCell>
                      {s.status === "completed" ? <ScorePill score={s.score} grade={s.grade} /> : <Badge variant="outline">{s.status}</Badge>}
                    </TableCell>
                    <TableCell className="tabular text-sm">
                      {s.score_delta === null || s.score_delta === undefined ? (
                        <span className="text-subtle">—</span>
                      ) : (
                        <span className={s.score_delta > 0 ? "text-ok" : s.score_delta < 0 ? "text-sev-high" : "text-muted-foreground"}>{formatDelta(s.score_delta)}</span>
                      )}
                    </TableCell>
                    <TableCell className="text-right">{s.status === "completed" && <ReportDownload scanId={s.id} size="sm" variant="ghost" />}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <div className="flex items-center justify-between border-t px-5 py-3 text-sm text-muted-foreground">
              <span>
                Showing {offset + 1} to {offset + items.length}
              </span>
              <div className="flex gap-2">
                <Button variant="secondary" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
                  Newer
                </Button>
                <Button variant="secondary" size="sm" disabled={!data.has_more} onClick={() => setOffset(offset + PAGE)}>
                  Older
                </Button>
              </div>
            </div>
          </>
        )}
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">
              <GitCompare className="size-4 text-muted-foreground" /> Compare two assessments
            </CardTitle>
            <CardDescription>See exactly which checks changed between any two assessments of the same domain.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="pt-4">
          {me?.plan.history_comparison ? (
            <Compare scans={forCompare?.items ?? []} />
          ) : (
            <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
              <Lock className="size-4" />
              Comparing any two assessments is part of the Pro plan. Business and Pro already compare each assessment with the previous one.
              <Button asChild variant="link" size="sm">
                <Link href="/billing">Compare plans</Link>
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}
