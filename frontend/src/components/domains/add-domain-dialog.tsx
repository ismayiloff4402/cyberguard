"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Loader2, Plus } from "lucide-react";
import { toast } from "sonner";
import { mutate } from "swr";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { FieldError } from "@/components/app/auth-layout";
import { api, ApiError } from "@/lib/api";
import type { Domain } from "@/lib/types";
import { domainProblem, normalizeDomainInput } from "@/lib/validation";

export function AddDomainDialog({ onAdded, trigger }: { onAdded?: (d: Domain) => void; trigger?: React.ReactNode }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [hostname, setHostname] = useState("");
  const [label, setLabel] = useState("");
  const [authorized, setAuthorized] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const reset = () => {
    setHostname("");
    setLabel("");
    setAuthorized(false);
    setError(null);
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const problem = domainProblem(hostname);
    if (problem) return setError(problem);
    if (!authorized) return setError("Confirm that you own this domain or are authorized to assess it.");
    setBusy(true);
    try {
      const domain = await api<Domain>("/domains", {
        method: "POST",
        body: { hostname: normalizeDomainInput(hostname), label: label.trim(), authorization_confirmed: true },
      });
      toast.success(`${domain.hostname} added`);
      void mutate("/me");
      setOpen(false);
      reset();
      onAdded?.(domain);
      router.push(`/domains/${domain.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The domain could not be added.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => { setOpen(v); if (!v) reset(); }}>
      <DialogTrigger asChild>
        {trigger ?? (
          <Button>
            <Plus /> Add domain
          </Button>
        )}
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add a domain</DialogTitle>
          <DialogDescription>
            CyberGuard reads public DNS records and your public website, the same information any visitor can see. No attacks or
            intrusive tests are run.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="hostname">Domain</Label>
            <Input id="hostname" placeholder="yourcompany.az" autoComplete="off" spellCheck={false} value={hostname} onChange={(e) => setHostname(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="label">
              Name <span className="font-normal text-muted-foreground">(optional)</span>
            </Label>
            <Input id="label" placeholder="Main website" maxLength={120} value={label} onChange={(e) => setLabel(e.target.value)} />
          </div>
          <label className="flex items-start gap-2.5 rounded-md border border-border-strong bg-secondary/50 p-3 text-sm">
            <Checkbox checked={authorized} onCheckedChange={(v) => setAuthorized(v === true)} className="mt-0.5" />
            <span>
              I confirm that my company owns this domain, or that I have written permission from its owner to assess it. This
              confirmation is recorded with my account.
            </span>
          </label>
          <FieldError message={error} />
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={busy || !hostname || !authorized}>
              {busy && <Loader2 className="animate-spin" />}
              Add domain
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
