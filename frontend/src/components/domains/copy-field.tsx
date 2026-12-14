"use client";

import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";

export function CopyField({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };
  return (
    <div>
      <p className="mb-1 text-xs text-muted-foreground">{label}</p>
      <div className="flex items-stretch overflow-hidden rounded-md border border-input bg-[#0a1122]">
        <code className="min-w-0 flex-1 break-all px-3 py-2 font-mono text-[13px] leading-5 text-foreground">{value}</code>
        <Button type="button" variant="ghost" size="icon" className="h-auto rounded-none border-l border-input" onClick={copy} aria-label={`Copy ${label}`}>
          {copied ? <Check className="text-ok" /> : <Copy />}
        </Button>
      </div>
    </div>
  );
}
