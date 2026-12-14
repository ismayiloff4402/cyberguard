"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/app/page-header";
import { ErrorState, PageSkeleton } from "@/components/app/states";
import { SeverityBadge, StatusBadge } from "@/components/security/severity";
import { RichText } from "@/components/security/rich-text";
import { useApi } from "@/lib/api";
import type { FindingDetail } from "@/lib/types";
import { formatDateTime } from "@/lib/format";

function EvidenceValue({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === "") return <span className="text-subtle">none</span>;
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-subtle">none</span>;
    return (
      <ul className="space-y-1">
        {value.slice(0, 25).map((v, i) => (
          <li key={i}>
            <EvidenceValue value={v} />
          </li>
        ))}
      </ul>
    );
  }
  if (typeof value === "object") {
    return (
      <dl className="space-y-1">
        {Object.entries(value as Record<string, unknown>).slice(0, 25).map(([k, v]) => (
          <div key={k} className="flex flex-wrap gap-x-2">
            <dt className="text-muted-foreground">{k}:</dt>
            <dd className="min-w-0 break-all">
              <EvidenceValue value={v} />
            </dd>
          </div>
        ))}
      </dl>
    );
  }
  return <span className="break-all">{String(value)}</span>;
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="mb-2 text-[15px] font-semibold">{title}</h2>
      <div className="prose-measure whitespace-pre-line text-[15px] leading-relaxed text-[#c9d1df]">{children}</div>
    </section>
  );
}

export default function FindingPage() {
  const { id, key } = useParams<{ id: string; key: string }>();
  const { data, error, isLoading, mutate } = useApi<FindingDetail>(`/scans/${id}/findings/${encodeURIComponent(key)}`);
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error?.message ?? "Unknown error"} onRetry={() => mutate()} />;
  const { finding, scan, history, related } = data;
  const evidence = Object.entries(finding.evidence ?? {});

  return (
    <>
      <PageHeader title={finding.title}>
        <Link href={`/scans/${scan.id}`} className="mb-2 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="size-4" /> {scan.hostname}, assessed {formatDateTime(scan.finished_at)}
        </Link>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          {finding.status === "fail" ? (
            <SeverityBadge severity={finding.severity} label={finding.severity_label} />
          ) : (
            <StatusBadge status={finding.status} label={finding.status_label} />
          )}
          <span className="text-sm text-muted-foreground">
            {finding.category_label}, {finding.check_name}
          </span>
        </div>
      </PageHeader>

      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="space-y-6">
          <Card>
            <CardContent className="space-y-7 p-6">
              <Section title="What we found"><RichText text={finding.description} /></Section>
              {finding.impact && <Section title="Why it matters"><RichText text={finding.impact} /></Section>}
              {finding.recommendation && <Section title="How to fix it"><RichText text={finding.recommendation} /></Section>}
              {finding.status === "fail" && (
                <p className="border-t pt-4 text-sm text-muted-foreground">
                  After you make the change, run a new assessment to confirm the fix. DNS changes can take up to an hour to be visible.
                </p>
              )}
            </CardContent>
          </Card>

          {evidence.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Technical evidence</CardTitle>
              </CardHeader>
              <CardContent className="pt-3">
                <dl className="divide-y divide-border/70 rounded-md border bg-[#0a1122] font-mono text-[13px]">
                  {evidence.map(([k, v]) => (
                    <div key={k} className="grid gap-1 px-4 py-2.5 sm:grid-cols-[180px_1fr]">
                      <dt className="text-muted-foreground">{k}</dt>
                      <dd className="min-w-0">
                        <EvidenceValue value={v} />
                      </dd>
                    </div>
                  ))}
                </dl>
                <p className="mt-2 text-xs text-subtle">Collected from public DNS and the public website during this assessment.</p>
              </CardContent>
            </Card>
          )}
        </div>

        <aside className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Effect on the score</CardTitle>
            </CardHeader>
            <CardContent className="pt-3 text-sm">
              {finding.status === "fail" ? (
                <p>
                  <span className="tabular text-2xl font-semibold">−{finding.deduction}</span>
                  <span className="ml-2 text-muted-foreground">points ({finding.severity_label})</span>
                </p>
              ) : (
                <p className="text-muted-foreground">
                  {finding.status === "not_assessed" ? "Not assessed, so it does not affect the score." : "No deduction."}
                </p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>This check over time</CardTitle>
            </CardHeader>
            <CardContent className="pt-3">
              <ol className="space-y-3">
                {history.map((h) => (
                  <li key={h.scan_id} className="text-sm">
                    <Link href={`/scans/${h.scan_id}/findings/${h.key}`} className={h.scan_id === scan.id ? "font-medium" : "hover:text-link"}>
                      {formatDateTime(h.date)}
                    </Link>
                    <div className="mt-1 flex items-start gap-2">
                      {h.status === "fail" ? <SeverityBadge severity={h.severity} /> : <StatusBadge status={h.status} label={h.status_label} />}
                      <span className="text-muted-foreground">{h.title}</span>
                    </div>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>

          {related.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Related results</CardTitle>
              </CardHeader>
              <CardContent className="pt-3">
                <ul className="space-y-2.5 text-sm">
                  {related.map((r) => (
                    <li key={r.key}>
                      <Link href={`/scans/${scan.id}/findings/${r.key}`} className="hover:text-link hover:underline">
                        {r.title}
                      </Link>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}
        </aside>
      </div>
    </>
  );
}
