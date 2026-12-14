"use client";

import { useState } from "react";
import { CircleCheck, Loader2 } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { PageHeader } from "@/components/app/page-header";
import { PageSkeleton } from "@/components/app/states";
import { useMe } from "@/components/app/me-context";
import { FieldError } from "@/components/app/auth-layout";
import { api, ApiError } from "@/lib/api";

export default function SupportPage() {
  const { me } = useMe();
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<{ ticket_id: string; priority: string } | null>(null);
  if (!me) return <PageSkeleton />;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (subject.trim().length < 3) return setError("Add a short subject (at least 3 characters).");
    if (message.trim().length < 10) return setError("Describe the problem in at least 10 characters.");
    setBusy(true);
    try {
      const res = await api<{ ticket_id: string; priority: string }>("/support", {
        method: "POST",
        body: { name: me.user.full_name || me.user.email, email: me.user.email, company: me.organization.name, subject: subject.trim(), message: message.trim() },
      });
      setSent(res);
      setSubject("");
      setMessage("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Your message could not be sent.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Support"
        description={
          me.plan.priority_support
            ? "Your Pro plan includes priority support: your requests go to the front of the queue."
            : "Questions about a finding, a fix or your account. We reply by e-mail on working days."
        }
      />
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Send a message</CardTitle>
              <CardDescription>We reply to {me.user.email}.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {sent ? (
              <Alert variant="success">
                <CircleCheck />
                <AlertDescription>
                  Message received. Reference {sent.ticket_id.slice(0, 8)}
                  {sent.priority === "high" ? ", marked as priority." : "."}{" "}
                  <button className="text-link hover:underline" onClick={() => setSent(null)}>
                    Send another
                  </button>
                </AlertDescription>
              </Alert>
            ) : (
              <form onSubmit={submit} className="space-y-4">
                <div className="space-y-1.5">
                  <Label htmlFor="subject">Subject</Label>
                  <Input id="subject" maxLength={200} value={subject} onChange={(e) => setSubject(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="message">Message</Label>
                  <Textarea id="message" rows={7} maxLength={5000} value={message} onChange={(e) => setMessage(e.target.value)} />
                  <p className="text-xs text-muted-foreground">Mention the domain and, if it is about a result, the finding title. Never send passwords.</p>
                </div>
                <FieldError message={error} />
                <Button type="submit" disabled={busy}>
                  {busy && <Loader2 className="animate-spin" />}
                  Send message
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Before you write</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 pt-3 text-sm text-muted-foreground">
            <p>Every finding has its own page with an explanation and fix steps. Open it from the assessment results.</p>
            <p>After changing DNS records (SPF, DMARC, verification), wait up to an hour before running a new assessment.</p>
            <p>If an assessment failed because the site was unreachable, check that the website is online and reachable over the public internet.</p>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
