import { CircleCheck, CircleX, CircleMinus } from "lucide-react";
import type { ScanSummary } from "@/lib/types";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

type State = "ok" | "bad" | "neutral";

function Fact({ label, value, state, hint }: { label: string; value: React.ReactNode; state: State; hint?: React.ReactNode }) {
  const Icon = state === "ok" ? CircleCheck : state === "bad" ? CircleX : CircleMinus;
  return (
    <div className="flex gap-3 py-2.5">
      <Icon aria-hidden className={cn("mt-0.5 size-4 shrink-0", state === "ok" ? "text-ok" : state === "bad" ? "text-sev-high" : "text-subtle")} />
      <div className="min-w-0">
        <dt className="text-xs text-muted-foreground">{label}</dt>
        <dd className="text-sm">{value}</dd>
        {hint && <dd className="text-xs text-subtle">{hint}</dd>}
      </div>
    </div>
  );
}

const SPOOF: Record<string, { text: string; state: State }> = {
  protected: { text: "Protected against spoofing", state: "ok" },
  partial: { text: "Partially protected", state: "bad" },
  vulnerable: { text: "Others can send e-mail as this domain", state: "bad" },
};

/** Plain-language facts pulled from the scan summary. Only shows what was actually observed. */
export function KeyFacts({ summary }: { summary: ScanSummary }) {
  const cert = summary.tls?.certificate;
  const email = summary.email;
  const https = summary.web?.https;
  const dns = summary.dns;
  const spoof = email?.spoofing_protection ? SPOOF[email.spoofing_protection] : null;
  return (
    <dl className="divide-y divide-border/70">
      <Fact
        label="HTTPS"
        state={https ? (https.cert_warning ? "bad" : "ok") : summary.web ? "bad" : "neutral"}
        value={https ? (https.cert_warning ? "Available, but browsers show a certificate warning" : "Available") : summary.web ? "Not available" : "Not assessed"}
        hint={https?.final_url}
      />
      <Fact
        label="Certificate"
        state={cert ? (cert.trusted && cert.days_left > 14 ? "ok" : "bad") : "neutral"}
        value={
          cert
            ? cert.days_left < 0
              ? `Expired on ${formatDate(cert.not_after)}`
              : `Valid until ${formatDate(cert.not_after)} (${cert.days_left} days)`
            : "Not assessed"
        }
        hint={cert ? `Issued by ${cert.issuer ?? "unknown"}${cert.trusted ? "" : ", not trusted by browsers"}` : undefined}
      />
      {summary.tls?.highest_protocol && (
        <Fact label="Newest TLS version" state="neutral" value={summary.tls.highest_protocol.replace("TLS_", "TLS ").replace("_", ".")} />
      )}
      <Fact
        label="E-mail"
        state={spoof ? spoof.state : "neutral"}
        value={spoof ? spoof.text : "Not assessed"}
        hint={email ? [email.spf ? "SPF present" : "No SPF", email.dmarc ? `DMARC policy ${email.dmarc.tags?.p ?? "?"}` : "No DMARC"].join(", ") : undefined}
      />
      {dns && (
        <Fact
          label="DNS"
          state={dns.dnssec ? "ok" : "neutral"}
          value={dns.dnssec ? "Signed with DNSSEC" : "Not signed with DNSSEC"}
          hint={dns.nameservers?.length ? `Name servers: ${dns.nameservers.slice(0, 2).join(", ")}${dns.nameservers.length > 2 ? "…" : ""}` : undefined}
        />
      )}
    </dl>
  );
}
