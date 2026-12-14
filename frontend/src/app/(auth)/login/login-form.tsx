"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { FieldError } from "@/components/app/auth-layout";
import { authConfigured } from "@/lib/env";
import { safeNext } from "@/lib/safe-next";
import { getSupabase } from "@/lib/supabase/client";

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const next = safeNext(params.get("next"));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const { error: err } = await getSupabase().auth.signInWithPassword({ email: email.trim(), password });
      if (err) {
        setError(
          err.message.toLowerCase().includes("not confirmed")
            ? "Confirm your e-mail address first. Check your inbox for the link we sent."
            : "The e-mail or password is incorrect.",
        );
        return;
      }
      router.replace(next);
      router.refresh();
    } catch {
      setError("Sign-in is unavailable right now. Try again in a moment.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      {params.get("error") === "link" && (
        <Alert variant="warning">
          <AlertDescription>That link is invalid or has expired. Sign in, or request a new password reset link.</AlertDescription>
        </Alert>
      )}
      {params.get("registered") && (
        <Alert variant="success">
          <AlertDescription>Check your inbox and confirm your e-mail address, then sign in.</AlertDescription>
        </Alert>
      )}
      <div className="space-y-1.5">
        <Label htmlFor="email">Work e-mail</Label>
        <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </div>
      <div className="space-y-1.5">
        <div className="flex items-center justify-between">
          <Label htmlFor="password">Password</Label>
          <Link href="/forgot-password" className="text-xs text-link hover:underline">
            Forgot password?
          </Link>
        </div>
        <Input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
      </div>
      <FieldError message={error} />
      <Button type="submit" className="w-full" disabled={busy || !authConfigured || !email || !password}>
        {busy && <Loader2 className="animate-spin" />}
        Sign in
      </Button>
    </form>
  );
}
