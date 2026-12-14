"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { FieldError } from "@/components/app/auth-layout";
import { authConfigured, env } from "@/lib/env";
import { getSupabase } from "@/lib/supabase/client";
import { passwordProblem } from "@/lib/validation";

export function RegisterForm() {
  const router = useRouter();
  const [form, setForm] = useState({ fullName: "", company: "", email: "", password: "", language: "en" });
  const [accepted, setAccepted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const pw = passwordProblem(form.password);
    if (pw) return setError(pw);
    if (!accepted) return setError("Confirm that you will only assess domains you own or are authorized to assess.");
    setBusy(true);
    try {
      const { data, error: err } = await getSupabase().auth.signUp({
        email: form.email.trim(),
        password: form.password,
        options: {
          emailRedirectTo: `${env.siteUrl}/auth/callback?next=/dashboard`,
          data: { full_name: form.fullName.trim(), company_name: form.company.trim(), language: form.language },
        },
      });
      if (err) {
        setError(err.message.includes("already") ? "An account with this e-mail already exists. Sign in instead." : err.message);
        return;
      }
      if (data.session) {
        router.replace("/dashboard");
        router.refresh();
      } else {
        router.replace("/login?registered=1");
      }
    } catch {
      setError("Registration is unavailable right now. Try again in a moment.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      <div className="space-y-1.5">
        <Label htmlFor="fullName">Your name</Label>
        <Input id="fullName" autoComplete="name" maxLength={120} value={form.fullName} onChange={set("fullName")} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="company">Company</Label>
        <Input id="company" autoComplete="organization" maxLength={120} value={form.company} onChange={set("company")} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="email">Work e-mail</Label>
        <Input id="email" type="email" autoComplete="email" required value={form.email} onChange={set("email")} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="password">Password</Label>
        <Input id="password" type="password" autoComplete="new-password" required minLength={10} value={form.password} onChange={set("password")} aria-describedby="pw-hint" />
        <p id="pw-hint" className="text-xs text-muted-foreground">
          At least 10 characters, with letters and numbers.
        </p>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="language">Language for reports and e-mails</Label>
        <Select value={form.language} onValueChange={(v) => setForm((f) => ({ ...f, language: v }))}>
          <SelectTrigger id="language">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="en">English</SelectItem>
            <SelectItem value="az">Azərbaycanca</SelectItem>
          </SelectContent>
        </Select>
      </div>
      <label className="flex items-start gap-2.5 text-sm text-muted-foreground">
        <Checkbox checked={accepted} onCheckedChange={(v) => setAccepted(v === true)} className="mt-0.5" />
        <span>I will only add domains that my company owns or that I am authorized in writing to assess.</span>
      </label>
      <FieldError message={error} />
      <Button type="submit" className="w-full" disabled={busy || !authConfigured || !form.email || !form.password}>
        {busy && <Loader2 className="animate-spin" />}
        Create account
      </Button>
    </form>
  );
}
