"use client";

import { useState } from "react";
import { CircleCheck, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { env } from "@/lib/env";
import { errorMessage } from "@/lib/api-errors";

export function ContactForm() {
  const [form, setForm] = useState({ name: "", email: "", company: "", subject: "", message: "", website: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (form.message.trim().length < 10) return setError("Write a message of at least 10 characters.");
    setBusy(true);
    try {
      const res = await fetch(`${env.apiUrl}/api/v1/public/support`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...form, subject: form.subject.trim() || "Question from the website" }),
        credentials: "omit",
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        return setError(errorMessage(res.status, body));
      }
      setSent(true);
    } catch {
      setError("The message could not be sent. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  };

  if (sent) {
    return (
      <div className="flex items-start gap-3 rounded-lg border border-ok/40 bg-ok/[0.06] p-5">
        <CircleCheck className="mt-0.5 size-5 text-ok" />
        <div>
          <p className="font-medium">Message received</p>
          <p className="text-sm text-muted-foreground">We reply by e-mail, usually within one working day.</p>
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
      <div className="space-y-1.5">
        <Label htmlFor="c-name">Name</Label>
        <Input id="c-name" required maxLength={120} autoComplete="name" value={form.name} onChange={set("name")} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="c-email">Work e-mail</Label>
        <Input id="c-email" type="email" required autoComplete="email" value={form.email} onChange={set("email")} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="c-company">Company</Label>
        <Input id="c-company" maxLength={160} autoComplete="organization" value={form.company} onChange={set("company")} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="c-subject">Subject</Label>
        <Input id="c-subject" maxLength={200} value={form.subject} onChange={set("subject")} />
      </div>
      <div className="hidden" aria-hidden>
        <label htmlFor="c-website">Website</label>
        <input id="c-website" tabIndex={-1} autoComplete="off" value={form.website} onChange={set("website")} />
      </div>
      <div className="space-y-1.5 sm:col-span-2">
        <Label htmlFor="c-message">Message</Label>
        <Textarea id="c-message" required rows={5} maxLength={5000} value={form.message} onChange={set("message")} />
      </div>
      {error && (
        <p role="alert" className="text-sm text-sev-critical sm:col-span-2">
          {error}
        </p>
      )}
      <div className="sm:col-span-2">
        <Button type="submit" disabled={busy || !form.name || !form.email || !form.message}>
          {busy && <Loader2 className="animate-spin" />}
          Send message
        </Button>
      </div>
    </form>
  );
}
