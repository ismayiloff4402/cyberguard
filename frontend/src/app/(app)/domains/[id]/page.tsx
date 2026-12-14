"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowLeft, BadgeCheck, Loader2, ShieldQuestion, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PageHeader } from "@/components/app/page-header";
import { ErrorState, PageSkeleton } from "@/components/app/states";
import { useMe } from "@/components/app/me-context";
import { ScanButton } from "@/components/domains/scan-button";
import { ScanStatusLabel } from "@/components/domains/scan-status";
import { VerificationPanel } from "@/components/domains/verification-panel";
import { MonitoringControls } from "@/components/domains/monitoring-settings";
import { DkimSelectors } from "@/components/domains/dkim-selectors";
import { ScoreDial, ScorePill } from "@/components/security/score-dial";
import { SeverityStrip } from "@/components/security/severity-strip";
import { ScoreHistoryChart } from "@/components/charts/score-history-chart";
import { api, ApiError, useApi } from "@/lib/api";
import type { Domain, DomainHistory, ScanBrief } from "@/lib/types";
import { formatDateTime, formatDelta } from "@/lib/format";

function DeleteDomain({ domain }: { domain: Domain }) {
  const router = useRouter();
  const { refresh } = useMe();
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const remove = async () => {
    setBusy(true);
    try {
      await api(`/domains/${domain.id}`, { method: "DELETE" });
      toast.success(`${domain.hostname} deleted`);
      refresh();
      router.replace("/domains");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "The domain could not be deleted.");
      setBusy(false);
    }
  };
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline" className="text-sev-critical">
          <Trash2 /> Delete domain
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete {domain.hostname}?</DialogTitle>
          <DialogDescription>
            All assessments, findings and reports for this domain are deleted permanently. Scheduled monitoring stops.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-1.5">
          <Label htmlFor="confirm-delete">Type the domain to confirm</Label>
          <Input id="confirm-delete" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="off" spellCheck={false} />
        </div>
        <DialogFooter>
          <Button variant="destructive" disabled={busy || confirm.trim().toLowerCase() !== domain.hostname} onClick={remove}>
            {busy && <Loader2 className="animate-spin" />}
            Delete permanently
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function DomainPage() {
  const { id } = useParams<{ id: string }>();
  const { me } = useMe();
  const { data: domain, error, isLoading, mutate } = useApi<Domain>(`/domains/${id}`);
  const busyScan = domain?.latest_scan && (domain.latest_scan.status === "queued" || domain.latest_scan.status === "running");
  const { data: scans, mutate: mutateScans } = useApi<ScanBrief[]>(domain ? `/domains/${id}/scans?limit=20` : null, {
    refreshInterval: busyScan ? 4000 : 0,
  });
  const { data: history } = useApi<DomainHistory>(domain ? `/domains/${id}/history?days=365` : null);

  if (isLoading) return <PageSkeleton />;
  if (error || !domain) return <ErrorState message={error?.message ?? "Unknown error"} onRetry={() => mutate()} />;

  const setDomain = (d: Domain) => mutate(d, { revalidate: false });
  const latestCompleted = scans?.find((s) => s.status === "completed");
  const running = scans?.find((s) => s.status === "queued" || s.status === "running");

  return (
    <>
      <PageHeader
        title={domain.hostname}
        description={domain.label || undefined}
        actions={
          <ScanButton domainId={domain.id} disabled={Boolean(running)} label={running ? "Assessment running" : "Run assessment"} onStarted={() => mutateScans()} />
        }
      >
        <Link href="/domains" className="mb-2 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="size-4" /> Domains
        </Link>
        <div className="mb-1">
          {domain.verified ? (
            <Badge variant="ok">
              <BadgeCheck /> Ownership verified
            </Badge>
          ) : (
            <Badge variant="outline">
              <ShieldQuestion /> Ownership not verified
            </Badge>
          )}
        </div>
      </PageHeader>

      <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Latest result</CardTitle>
              <CardDescription>{latestCompleted ? formatDateTime(latestCompleted.finished_at) : "No completed assessment yet"}</CardDescription>
            </div>
            {latestCompleted && (
              <Button asChild variant="secondary" size="sm">
                <Link href={`/scans/${latestCompleted.id}`}>Open results</Link>
              </Button>
            )}
          </CardHeader>
          <CardContent className="flex flex-col items-center gap-5">
            <ScoreDial score={latestCompleted?.score ?? null} grade={latestCompleted?.grade} size={190} />
            {latestCompleted && <SeverityStrip counts={latestCompleted.severity_counts} className="w-full" href={`/scans/${latestCompleted.id}`} />}
            {running && (
              <Link href={`/scans/${running.id}`} className="text-sm">
                <ScanStatusLabel status={running.status} /> <span className="text-muted-foreground">View progress</span>
              </Link>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Score history</CardTitle>
              <CardDescription>Completed assessments in the last 12 months</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <ScoreHistoryChart
              points={(history?.points ?? []).map((p) => ({ domain_id: domain.id, hostname: domain.hostname, score: p.score, date: p.date }))}
              domains={[{ id: domain.id, hostname: domain.hostname }]}
              height={280}
            />
          </CardContent>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <VerificationPanel domain={domain} onChange={setDomain} />
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>Scheduled monitoring</CardTitle>
                <CardDescription>Re-assess automatically and get alerted when something changes.</CardDescription>
              </div>
            </CardHeader>
            <CardContent className="pt-3">{me && <MonitoringControls domain={domain} plan={me.plan} onChange={setDomain} />}</CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>DKIM selectors</CardTitle>
            </CardHeader>
            <CardContent className="pt-3">
              <DkimSelectors domain={domain} onChange={setDomain} />
            </CardContent>
          </Card>
        </div>
      </div>

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>Assessment history</CardTitle>
        </CardHeader>
        <CardContent className="px-0 pb-1 pt-3">
          {!scans?.length ? (
            <p className="px-5 pb-4 text-sm text-muted-foreground">No assessments yet. Run the first one to see results here.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Started</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Checks</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Score</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {scans.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell className="whitespace-nowrap">
                      <Link href={`/scans/${s.id}`} className="hover:text-link hover:underline">
                        {formatDateTime(s.created_at)}
                      </Link>
                    </TableCell>
                    <TableCell className="text-muted-foreground">{s.trigger === "scheduled" ? "Scheduled" : "Manual"}</TableCell>
                    <TableCell className="text-muted-foreground">{s.profile === "extended" ? "Extended" : "Baseline"}</TableCell>
                    <TableCell>
                      <ScanStatusLabel status={s.status} />
                    </TableCell>
                    <TableCell className="text-right">
                      {s.status === "completed" ? (
                        <span className="inline-flex items-center gap-2">
                          {s.score_delta ? <span className={s.score_delta > 0 ? "text-xs text-ok" : "text-xs text-sev-high"}>{formatDelta(s.score_delta)}</span> : null}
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
          )}
        </CardContent>
      </Card>

      <section className="mt-10 border-t pt-6">
        <h2 className="text-sm font-medium">Delete this domain</h2>
        <p className="mb-3 mt-1 text-sm text-muted-foreground">Removes the domain and its full assessment history from your account.</p>
        <DeleteDomain domain={domain} />
      </section>
    </>
  );
}
