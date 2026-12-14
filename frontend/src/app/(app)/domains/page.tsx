"use client";

import Link from "next/link";
import { BadgeCheck, Globe, ShieldQuestion } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/app/states";
import { useMe } from "@/components/app/me-context";
import { AddDomainDialog } from "@/components/domains/add-domain-dialog";
import { ScanButton } from "@/components/domains/scan-button";
import { ScanStatusLabel } from "@/components/domains/scan-status";
import { ScorePill } from "@/components/security/score-dial";
import { useApi } from "@/lib/api";
import type { Domain } from "@/lib/types";
import { formatInterval, formatRelative } from "@/lib/format";

export default function DomainsPage() {
  const { me, refresh } = useMe();
  const { data, error, isLoading, mutate } = useApi<Domain[]>("/domains");
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error?.message ?? "Unknown error"} onRetry={() => mutate()} />;

  const usage = me?.usage;
  const atLimit = usage ? usage.domains_used >= usage.domains_limit : false;

  return (
    <>
      <PageHeader
        title="Domains"
        description={
          usage ? (
            <>
              {usage.domains_used} of {usage.domains_limit} domains on the {me?.plan.name} plan.{" "}
              {atLimit && (
                <Link href="/billing" className="text-link hover:underline">
                  Upgrade to add more.
                </Link>
              )}
            </>
          ) : undefined
        }
        actions={!atLimit && <AddDomainDialog onAdded={() => { mutate(); refresh(); }} />}
      />
      {data.length === 0 ? (
        <EmptyState icon={Globe} title="No domains yet" action={<AddDomainDialog />}>
          Add the domain your business uses for its website and e-mail. You will be asked to confirm that you are authorized to assess it.
        </EmptyState>
      ) : (
        <Card>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Domain</TableHead>
                <TableHead>Ownership</TableHead>
                <TableHead>Latest assessment</TableHead>
                <TableHead>Score</TableHead>
                <TableHead>Monitoring</TableHead>
                <TableHead className="text-right">
                  <span className="sr-only">Actions</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.map((d) => {
                const latest = d.latest_scan;
                const busy = latest?.status === "queued" || latest?.status === "running";
                return (
                  <TableRow key={d.id}>
                    <TableCell>
                      <Link href={`/domains/${d.id}`} className="font-medium hover:text-link hover:underline">
                        {d.hostname}
                      </Link>
                      {d.label && <p className="text-xs text-muted-foreground">{d.label}</p>}
                    </TableCell>
                    <TableCell>
                      {d.verified ? (
                        <Badge variant="ok">
                          <BadgeCheck /> Verified
                        </Badge>
                      ) : (
                        <Badge variant="outline">
                          <ShieldQuestion /> Not verified
                        </Badge>
                      )}
                    </TableCell>
                    <TableCell>
                      {latest ? (
                        <div>
                          {latest.status === "completed" ? (
                            <Link href={`/scans/${latest.id}`} className="text-sm hover:text-link hover:underline">
                              {formatRelative(latest.finished_at ?? latest.created_at)}
                            </Link>
                          ) : (
                            <Link href={`/scans/${latest.id}`}>
                              <ScanStatusLabel status={latest.status} />
                            </Link>
                          )}
                        </div>
                      ) : (
                        <span className="text-sm text-subtle">Never</span>
                      )}
                    </TableCell>
                    <TableCell>
                      <ScorePill score={d.last_score} grade={latest?.status === "completed" ? latest.grade : undefined} />
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {d.monitoring_enabled ? formatInterval(d.monitoring_interval_hours) : "Off"}
                    </TableCell>
                    <TableCell className="text-right">
                      <ScanButton domainId={d.id} size="sm" variant="secondary" label={busy ? "Running" : "Assess now"} disabled={busy} />
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </Card>
      )}
    </>
  );
}
