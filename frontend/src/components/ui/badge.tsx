import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-1.5 py-0.5 text-xs font-medium [&_svg]:size-3.5 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        default: "border-border-strong bg-secondary text-foreground",
        accent: "border-[#2f4f86] bg-[#13254a] text-[#a9c6ff]",
        outline: "border-border-strong text-muted-foreground",
        ok: "border-ok/40 bg-ok/10 text-ok",
        warn: "border-sev-medium/40 bg-sev-medium/10 text-sev-medium",
        danger: "border-sev-critical/40 bg-sev-critical/10 text-sev-critical",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

export function Badge({ className, variant, ...props }: React.ComponentProps<"span"> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
