"use client";

import { useState } from "react";
import { BadgeCheck, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { CopyField } from "@/components/domains/copy-field";
import { api, ApiError } from "@/lib/api";
import type { Domain } from "@/lib/types";
import { formatDate } from "@/lib/format";

export function VerificationPanel({ domain, onChange }: { domain: Domain; onChange: (d: Domain) => void }) {
  const [busy, setBusy] = useState<null | "dns" | "http">(null);
  const [result, setResult] = useState<string | null>(null);

  if (domain.verified) {
    return (
      <Card>
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">
              <BadgeCheck className="size-4 text-ok" /> Ownership verified
            </CardTitle>
            <CardDescription>
              Verified {domain.verification_method === "http" ? "with a file on the website" : "with a DNS record"} on {formatDate(domain.verified_at)}.
              Scheduled monitoring and the extended checks are available.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="pt-3 text-sm text-muted-foreground">
          You can remove the verification record now. If ownership of the domain changes, delete it from CyberGuard.
        </CardContent>
      </Card>
    );
  }

  const v = domain.verification;
  const verify = async (method: "dns" | "http") => {
    setBusy(method);
    setResult(null);
    try {
      const res = await api<{ verified: boolean; detail: string; domain: Domain }>(`/domains/${domain.id}/verify`, { method: "POST", body: { method } });
      onChange(res.domain);
      if (res.verified) toast.success("Ownership verified");
      else setResult(res.detail);
    } catch (err) {
      setResult(err instanceof ApiError ? err.message : "Verification could not be checked right now.");
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Verify that you own this domain</CardTitle>
          <CardDescription className="prose-measure">
            Verification unlocks scheduled monitoring and the extended checks (exposed source-code and configuration files, DNS zone
            transfer). Baseline assessments work without it.
          </CardDescription>
        </div>
      </CardHeader>
      <CardContent className="pt-2">
        {v && (
          <Tabs defaultValue="dns">
            <TabsList>
              <TabsTrigger value="dns">DNS record (recommended)</TabsTrigger>
              <TabsTrigger value="http">File on your website</TabsTrigger>
            </TabsList>
            <TabsContent value="dns" className="space-y-4">
              <p className="text-sm text-muted-foreground">
                In your DNS provider, add a TXT record with this value. Use either name. DNS changes can take up to an hour to appear.
              </p>
              <div className="grid gap-3 md:grid-cols-[1fr_2fr]">
                <CopyField label="Type" value={v.dns.type} />
                <CopyField label="Name" value={v.dns.names[1] ?? v.dns.names[0]} />
              </div>
              <CopyField label="Value" value={v.dns.value} />
              <p className="text-xs text-muted-foreground">Or put the same record directly on {v.dns.names[0]}.</p>
              <Button onClick={() => verify("dns")} disabled={busy !== null}>
                {busy === "dns" && <Loader2 className="animate-spin" />}
                Check DNS record
              </Button>
            </TabsContent>
            <TabsContent value="http" className="space-y-4">
              <p className="text-sm text-muted-foreground">Publish a plain-text file at this address containing only the line below.</p>
              <CopyField label="Address" value={v.http.url} />
              <CopyField label="File content" value={v.http.content} />
              <Button onClick={() => verify("http")} disabled={busy !== null}>
                {busy === "http" && <Loader2 className="animate-spin" />}
                Check file
              </Button>
            </TabsContent>
          </Tabs>
        )}
        {result && (
          <Alert variant="warning" className="mt-4">
            <AlertDescription>{result}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  );
}
