"use client";

import { useState } from "react";
import { ChevronDown, Download, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { ApiError, downloadFile } from "@/lib/api";

export function ReportDownload({ scanId, size = "default", variant = "secondary" }: { scanId: string; size?: "default" | "sm"; variant?: "secondary" | "ghost" | "default" }) {
  const [busy, setBusy] = useState(false);
  const download = async (lang: "en" | "az") => {
    setBusy(true);
    try {
      await downloadFile(`/scans/${scanId}/report.pdf`, { lang }, `cyberguard-report-${lang}.pdf`);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "The report could not be downloaded.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant={variant} size={size} disabled={busy}>
          {busy ? <Loader2 className="animate-spin" /> : <Download />}
          PDF report
          <ChevronDown className="opacity-70" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => download("en")}>English</DropdownMenuItem>
        <DropdownMenuItem onSelect={() => download("az")}>Azərbaycanca</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
