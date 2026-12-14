"use client";

import { useState } from "react";
import { Loader2, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import type { Domain } from "@/lib/types";
import { SELECTOR_RE } from "@/lib/validation";

export function DkimSelectors({ domain, onChange }: { domain: Domain; onChange: (d: Domain) => void }) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async (selectors: string[]) => {
    setBusy(true);
    try {
      const d = await api<Domain>(`/domains/${domain.id}`, { method: "PATCH", body: { dkim_selectors: selectors } });
      onChange(d);
      toast.success("DKIM selectors saved. They are checked in the next assessment.");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Selectors could not be saved.");
    } finally {
      setBusy(false);
    }
  };
  const add = (e: React.FormEvent) => {
    e.preventDefault();
    const s = value.trim().toLowerCase();
    if (!s) return;
    if (!SELECTOR_RE.test(s)) return toast.error("A selector uses letters, numbers, dots, dashes or underscores, like selector1 or google.");
    if (domain.dkim_selectors.includes(s)) return setValue("");
    if (domain.dkim_selectors.length >= 10) return toast.error("You can add up to 10 selectors.");
    setValue("");
    save([...domain.dkim_selectors, s]);
  };
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        Each assessment tries about 30 selectors that common e-mail providers use. If yours uses a custom one (you can see it in the
        <code className="mx-1 font-mono text-xs">s=</code>
        part of the DKIM-Signature header of an e-mail you sent), add it here. A selector that is not found does not prove DKIM is missing.
      </p>
      {domain.dkim_selectors.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {domain.dkim_selectors.map((s) => (
            <li key={s} className="inline-flex items-center gap-1 rounded-md border border-border-strong bg-secondary py-0.5 pl-2 pr-1 font-mono text-xs">
              {s}
              <button
                type="button"
                className="rounded p-0.5 text-muted-foreground hover:bg-accent hover:text-foreground"
                onClick={() => save(domain.dkim_selectors.filter((x) => x !== s))}
                aria-label={`Remove selector ${s}`}
                disabled={busy}
              >
                <X className="size-3" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={add} className="flex max-w-sm gap-2">
        <Input value={value} onChange={(e) => setValue(e.target.value)} placeholder="selector1" maxLength={63} spellCheck={false} aria-label="DKIM selector" />
        <Button type="submit" variant="secondary" disabled={busy || !value.trim()}>
          {busy && <Loader2 className="animate-spin" />}
          Add
        </Button>
      </form>
    </div>
  );
}
