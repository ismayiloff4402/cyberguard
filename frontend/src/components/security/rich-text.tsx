import { Fragment } from "react";

/** Splits finding text on `backtick` spans. Odd indexes are code. */
export function splitCode(text: string): string[] {
  return text.split(/`([^`]+)`/);
}

/** Plain text with `code` spans, as written by the scanner's finding catalogue. */
export function RichText({ text, plain = false, className }: { text: string; plain?: boolean; className?: string }) {
  const parts = splitCode(text);
  return (
    <span className={className}>
      {parts.map((part, i) =>
        i % 2 === 1 ? (
          plain ? (
            <Fragment key={i}>{part}</Fragment>
          ) : (
            <code key={i} className="rounded-sm border border-border bg-muted px-1 py-px font-mono text-[0.86em] text-foreground [overflow-wrap:anywhere]">
              {part}
            </code>
          )
        ) : (
          <Fragment key={i}>{part}</Fragment>
        ),
      )}
    </span>
  );
}
