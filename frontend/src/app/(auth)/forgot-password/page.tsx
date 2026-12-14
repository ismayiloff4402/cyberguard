"use client";

import Link from "next/link";
import { useState } from "react";
import { Loader2 } from "lucide-react";
import { AuthLayout, FieldError } from "@/components/app/auth-layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { authConfigured, env } from "@/lib/env";
import { getSupabase } from "@/lib/supabase/client";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { error: err } = await getSupabase().auth.resetPasswordForEmail(email.trim(), {
        redirectTo: `${env.siteUrl}/auth/callback?next=/reset-password`,
      });
      if (err && err.status === 429) {
        setError("Too many requests. Wait a few minutes and try again.");
        return;
      }
      // Same message whether or not the account exists, so the form cannot be used to discover accounts.
      setSent(true);
    } catch {
      setError("Password reset is unavailable right now. Try again in a moment.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout
      title="Reset your password"
      description="We will e-mail you a link to choose a new password."
      footer={
        <Link href="/login" className="text-link hover:underline">
          Back to sign in
        </Link>
      }
    >
      {sent ? (
        <Alert variant="success">
          <AlertDescription>If an account exists for {email}, a reset link is on its way. The link expires in one hour.</AlertDescription>
        </Alert>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="email">Work e-mail</Label>
            <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <FieldError message={error} />
          <Button type="submit" className="w-full" disabled={busy || !authConfigured || !email}>
            {busy && <Loader2 className="animate-spin" />}
            Send reset link
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
