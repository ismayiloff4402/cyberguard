"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { PageHeader } from "@/components/app/page-header";
import { PageSkeleton } from "@/components/app/states";
import { useMe } from "@/components/app/me-context";
import { FieldError } from "@/components/app/auth-layout";
import { api, ApiError } from "@/lib/api";
import { getSupabase } from "@/lib/supabase/client";
import type { Me } from "@/lib/types";
import { passwordProblem } from "@/lib/validation";
import { formatDate } from "@/lib/format";

function ProfileCard({ me, onSaved }: { me: Me; onSaved: (m: Me) => void }) {
  const [name, setName] = useState(me.user.full_name);
  const [language, setLanguage] = useState<"en" | "az">(me.user.language);
  const [busy, setBusy] = useState(false);
  const dirty = name !== me.user.full_name || language !== me.user.language;
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      onSaved(await api<Me>("/me", { method: "PATCH", body: { full_name: name.trim(), language } }));
      toast.success("Profile saved");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Profile could not be saved.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card>
      <form onSubmit={save}>
        <CardHeader>
          <div>
            <CardTitle>Profile</CardTitle>
            <CardDescription>Signed in as {me.user.email}. Member since {formatDate(me.user.created_at)}.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="full-name">Name</Label>
            <Input id="full-name" maxLength={120} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="lang">Language for findings, reports and e-mails</Label>
            <Select value={language} onValueChange={(v) => setLanguage(v as "en" | "az")}>
              <SelectTrigger id="lang">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="en">English</SelectItem>
                <SelectItem value="az">Azərbaycanca</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </CardContent>
        <CardFooter>
          <Button type="submit" disabled={busy || !dirty}>
            {busy && <Loader2 className="animate-spin" />}
            Save profile
          </Button>
        </CardFooter>
      </form>
    </Card>
  );
}

function OrganizationCard({ me, onSaved }: { me: Me; onSaved: (m: Me) => void }) {
  const [name, setName] = useState(me.organization.name);
  const [busy, setBusy] = useState(false);
  const canEdit = me.organization.role === "owner" || me.organization.role === "admin";
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      onSaved(await api<Me>("/org", { method: "PATCH", body: { name: name.trim() } }));
      toast.success("Organization saved");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Organization could not be saved.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card>
      <form onSubmit={save}>
        <CardHeader>
          <div>
            <CardTitle>Organization</CardTitle>
            <CardDescription>Shown on PDF reports. Your role: {me.organization.role}.</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <div className="max-w-md space-y-1.5">
            <Label htmlFor="org-name">Company name</Label>
            <Input id="org-name" maxLength={120} value={name} disabled={!canEdit} onChange={(e) => setName(e.target.value)} autoComplete="organization" />
          </div>
        </CardContent>
        <CardFooter>
          <Button type="submit" disabled={busy || !canEdit || name.trim() === me.organization.name || !name.trim()}>
            {busy && <Loader2 className="animate-spin" />}
            Save organization
          </Button>
        </CardFooter>
      </form>
    </Card>
  );
}

function SecurityCard() {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const change = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const problem = passwordProblem(password);
    if (problem) return setError(problem);
    if (password !== confirm) return setError("The two passwords do not match.");
    setBusy(true);
    try {
      const { error: err } = await getSupabase().auth.updateUser({ password });
      if (err) return setError(err.message);
      setPassword("");
      setConfirm("");
      toast.success("Password changed");
    } finally {
      setBusy(false);
    }
  };
  const signOutEverywhere = async () => {
    await getSupabase().auth.signOut({ scope: "global" });
    router.replace("/login");
    router.refresh();
  };
  return (
    <Card>
      <form onSubmit={change}>
        <CardHeader>
          <div>
            <CardTitle>Sign-in security</CardTitle>
            <CardDescription>Change your password, or sign out on every device.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="new-password">New password</Label>
            <Input id="new-password" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="confirm-password">Repeat new password</Label>
            <Input id="confirm-password" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </div>
          <div className="md:col-span-2">
            <FieldError message={error} />
          </div>
        </CardContent>
        <CardFooter className="flex-wrap justify-between">
          <Button type="submit" disabled={busy || !password}>
            {busy && <Loader2 className="animate-spin" />}
            Change password
          </Button>
          <Button type="button" variant="ghost" onClick={signOutEverywhere}>
            Sign out on all devices
          </Button>
        </CardFooter>
      </form>
    </Card>
  );
}

function DeleteAccount({ me }: { me: Me }) {
  const router = useRouter();
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const remove = async () => {
    setBusy(true);
    try {
      await api("/me", { method: "DELETE" });
      await getSupabase().auth.signOut().catch(() => undefined);
      router.replace("/?account=deleted");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "The account could not be deleted.");
      setBusy(false);
    }
  };
  return (
    <section className="border-t pt-6">
      <h2 className="text-sm font-medium">Delete account</h2>
      <p className="mb-3 mt-1 max-w-2xl text-sm text-muted-foreground">
        Deletes your user and, if you are the only member, the organization with all domains, assessments and reports. Active paid periods are not
        refunded automatically; contact support first if you have one.
      </p>
      <Dialog>
        <DialogTrigger asChild>
          <Button variant="outline" className="text-sev-critical">
            Delete my account
          </Button>
        </DialogTrigger>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete your CyberGuard account?</DialogTitle>
            <DialogDescription>This cannot be undone. Type your e-mail address to confirm.</DialogDescription>
          </DialogHeader>
          <Input value={confirm} onChange={(e) => setConfirm(e.target.value)} placeholder={me.user.email} autoComplete="off" aria-label="Your e-mail address" />
          <DialogFooter>
            <Button variant="destructive" disabled={busy || confirm.trim().toLowerCase() !== me.user.email.toLowerCase()} onClick={remove}>
              {busy && <Loader2 className="animate-spin" />}
              Delete permanently
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  );
}

export default function SettingsPage() {
  const { me, refresh } = useMe();
  if (!me) return <PageSkeleton />;
  const onSaved = (m: Me) => refresh(m, { revalidate: false });
  return (
    <>
      <PageHeader title="Settings" />
      <div className="space-y-6">
        <ProfileCard me={me} onSaved={onSaved} />
        <OrganizationCard me={me} onSaved={onSaved} />
        <SecurityCard />
        <DeleteAccount me={me} />
      </div>
    </>
  );
}
