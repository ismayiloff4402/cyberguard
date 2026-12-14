"use client";

import Link from "next/link";
import { useState } from "react";
import { CircleCheck, Loader2, OctagonAlert, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SeverityBadge, StatusBadge } from "@/components/security/severity";
import { env } from "@/lib/env";
import { errorMessage } from "@/lib/api-errors";
import type { PublicEmailCheckResult, Spoofing } from "@/lib/types";
import { domainProblem, normalizeDomainInput } from "@/lib/validation";
import { cn } from "@/lib/utils";
import { RichText } from "@/components/security/rich-text";

const VERDICT: Record<Spoofing, { Icon: typeof CircleCheck; cls: string; text: string }> = {
  protected: { Icon: CircleCheck, cls: "border-ok/40 bg-ok/[0.07] text-ok", text: "Receiving servers are told to reject e-mail that fakes this domain." },
  partial: { Icon: TriangleAlert, cls: "border-sev-medium/40 bg-sev-medium/[0.07] text-sev-medium", text: "Some protection is in place, but fake e-mail can still reach inboxes." },
  vulnerable: { Icon: OctagonAlert, cls: "border-sev-critical/40 bg-sev-critical/[0.07] text-sev-critical", text: "Anyone can send e-mail that appears to come from this domain." },
};

export function EmailCheck() {
  const [domain, setDomain] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PublicEmailCheckResult | null>(null);

  const run = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const problem = domainProblem(domain);
    if (problem) return setError(problem);
    setBusy(true);
    setResult(null);
    try {
      const res = await fetch(`${env.apiUrl}/api/v1/public/email-check?lang=en`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ domain: normalizeDomainInput(domain) }),
        credentials: "omit",
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) return setError(errorMessage(res.status, body));
      setResult(body as PublicEmailCheckResult);
    } catch {
      setError("The check could not reach the CyberGuard API. Try again in a moment.");
    } finally {
      setBusy(false);
    }
  };

  const verdict = result ? VERDICT[result.spoofing_protection] : null;
  const order = ["email.spf", "email.dmarc", "email.dkim"];

  return (
    <div className="rounded-xl border border-border-strong bg-card">
      <form onSubmit={run} className="border-b p-5">
        <label htmlFor="check-domain" className="block font-medium">
          Can someone send e-mail pretending to be your company?
        </label>
        <p className="mt-1 text-sm text-muted-foreground">Free check of SPF, DKIM and DMARC from public DNS. Nothing is stored.</p>
        <div className="mt-4 flex gap-2">
          <Input
            id="check-domain"
            placeholder="yourcompany.az"
            value={domain}
            onChange={(e) => setDomain(e.target.value)}
            autoComplete="off"
            spellCheck={false}
            inputMode="url"
            className="h-10"
          />
          <Button type="submit" size="lg" className="h-10" disabled={busy || !domain.trim()}>
            {busy && <Loader2 className="animate-spin" />}
            Check
          </Button>
        </div>
        {error && (
          <p role="alert" className="mt-2 text-sm text-sev-critical">
            {error}
          </p>
        )}
      </form>
      <div className="p-5" aria-live="polite">
        {!result && !busy && (
          <ul className="space-y-3 text-sm text-muted-foreground">
            <li>
              <span className="font-medium text-foreground">SPF</span> lists the servers allowed to send your e-mail.
            </li>
            <li>
              <span className="font-medium text-foreground">DKIM</span> signs each message so it cannot be altered.
            </li>
            <li>
              <span className="font-medium text-foreground">DMARC</span> tells inboxes to reject messages that fail both.
            </li>
          </ul>
        )}
        {busy && <p className="text-sm text-muted-foreground">Reading public DNS records for {normalizeDomainInput(domain)}…</p>}
        {result && verdict && (
          <div className="space-y-4">
            <div className={cn("flex items-start gap-3 rounded-md border px-3 py-2.5", verdict.cls)}>
              <verdict.Icon className="mt-0.5 size-5 shrink-0" />
              <div>
                <p className="font-semibold">
                  {result.domain}: {result.spoofing_label}
                </p>
                <p className="text-sm text-foreground/80">{verdict.text}</p>
              </div>
            </div>
            <ul className="divide-y divide-border/70">
              {[...result.findings]
                .sort((a, b) => order.findIndex((o) => a.key.startsWith(o)) - order.findIndex((o) => b.key.startsWith(o)))
                .map((f) => (
                  <li key={f.key} className="py-2.5">
                    <div className="flex items-start gap-3">
                      <div className="w-24 shrink-0">
                        {f.status === "fail" ? <SeverityBadge severity={f.severity} label={f.severity_label} /> : <StatusBadge status={f.status} />}
                      </div>
                      <div className="min-w-0">
                        <p className="text-sm font-medium">{f.title}</p>
                        {f.status === "fail" && f.recommendation && <p className="mt-0.5 line-clamp-3 text-sm text-muted-foreground"><RichText text={f.recommendation} /></p>}
                      </div>
                    </div>
                  </li>
                ))}
            </ul>
            <p className="text-sm text-muted-foreground">
              The full assessment also checks your website, certificate and DNS, and explains every fix step by step.{" "}
              <Link href="/register" className="text-link hover:underline">
                Create a free account
              </Link>
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
