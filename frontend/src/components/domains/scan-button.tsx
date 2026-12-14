"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Loader2, Play } from "lucide-react";
import { toast } from "sonner";
import { mutate } from "swr";
import { Button, type ButtonProps } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import type { ScanBrief } from "@/lib/types";

export function ScanButton({
  domainId,
  disabled,
  label = "Run assessment",
  navigate = true,
  onStarted,
  ...props
}: { domainId: string; label?: string; navigate?: boolean; onStarted?: (s: ScanBrief) => void } & Omit<ButtonProps, "onClick">) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const start = async () => {
    setBusy(true);
    try {
      const scan = await api<ScanBrief>(`/domains/${domainId}/scans`, { method: "POST" });
      onStarted?.(scan);
      void mutate("/me");
      toast.success("Assessment started", { description: "It usually finishes within two minutes." });
      if (navigate) router.push(`/scans/${scan.id}`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "The assessment could not be started.";
      toast.error(msg, err instanceof ApiError && err.status === 402 ? { action: { label: "See plans", onClick: () => router.push("/billing") } } : undefined);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Button onClick={start} disabled={busy || disabled} {...props}>
      {busy ? <Loader2 className="animate-spin" /> : <Play />}
      {label}
    </Button>
  );
}
