import type { Severity } from "@/lib/types";

const dateFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
const dateTimeFmt = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
});
const shortDateFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });

function toDate(value: string | Date | null | undefined): Date | null {
  if (!value) return null;
  const d = value instanceof Date ? value : new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function formatDate(value: string | Date | null | undefined, fallback = "—"): string {
  const d = toDate(value);
  return d ? dateFmt.format(d) : fallback;
}

export function formatDateTime(value: string | Date | null | undefined, fallback = "—"): string {
  const d = toDate(value);
  return d ? dateTimeFmt.format(d) : fallback;
}

export function formatShortDate(value: string | Date | null | undefined): string {
  const d = toDate(value);
  return d ? shortDateFmt.format(d) : "";
}

/** "in 3 hours", "5 minutes ago". */
export function formatRelative(value: string | Date | null | undefined, now: Date = new Date(), fallback = "—"): string {
  const d = toDate(value);
  if (!d) return fallback;
  const diff = d.getTime() - now.getTime();
  const abs = Math.abs(diff);
  const units: [Intl.RelativeTimeFormatUnit, number][] = [
    ["day", 86_400_000],
    ["hour", 3_600_000],
    ["minute", 60_000],
  ];
  const rtf = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  for (const [unit, ms] of units) {
    if (abs >= ms) return rtf.format(Math.round(diff / ms), unit);
  }
  return diff >= 0 ? "in under a minute" : "just now";
}

export function formatInterval(hours: number): string {
  if (hours % 168 === 0) return hours === 168 ? "Weekly" : `Every ${hours / 168} weeks`;
  if (hours % 24 === 0) return hours === 24 ? "Daily" : `Every ${hours / 24} days`;
  return `Every ${hours} hours`;
}

export function formatMoney(amount: string | number, currency: string): string {
  const n = typeof amount === "string" ? Number(amount) : amount;
  if (!Number.isFinite(n)) return `${amount} ${currency}`;
  const digits = Number.isInteger(n) ? 0 : 2;
  return `${n.toLocaleString("en-GB", { minimumFractionDigits: digits, maximumFractionDigits: 2 })} ${currency}`;
}

export function formatDelta(delta: number | null | undefined): string {
  if (delta === null || delta === undefined) return "";
  if (delta === 0) return "±0";
  return delta > 0 ? `+${delta}` : `−${Math.abs(delta)}`;
}

export const SEVERITY_ORDER: Severity[] = ["critical", "high", "medium", "low", "info"];

export const SEVERITY_LABEL: Record<Severity, string> = {
  critical: "Critical", high: "High", medium: "Medium", low: "Low", info: "Informational",
};

export function pluralize(n: number, one: string, many?: string): string {
  return `${n} ${n === 1 ? one : many ?? `${one}s`}`;
}
