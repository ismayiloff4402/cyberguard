import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const alertVariants = cva("relative flex gap-3 rounded-lg border px-4 py-3 text-sm [&>svg]:mt-0.5 [&>svg]:size-4 [&>svg]:shrink-0", {
  variants: {
    variant: {
      default: "border-border-strong bg-secondary/60 text-foreground [&>svg]:text-muted-foreground",
      info: "border-[#2f4f86] bg-[#101f3d] text-foreground [&>svg]:text-[#8db4ff]",
      warning: "border-sev-medium/40 bg-sev-medium/[0.07] text-foreground [&>svg]:text-sev-medium",
      danger: "border-sev-critical/40 bg-sev-critical/[0.07] text-foreground [&>svg]:text-sev-critical",
      success: "border-ok/40 bg-ok/[0.07] text-foreground [&>svg]:text-ok",
    },
  },
  defaultVariants: { variant: "default" },
});

export function Alert({ className, variant, ...props }: React.ComponentProps<"div"> & VariantProps<typeof alertVariants>) {
  return <div role="status" className={cn(alertVariants({ variant }), className)} {...props} />;
}

export function AlertTitle({ className, ...props }: React.ComponentProps<"p">) {
  return <p className={cn("font-medium leading-5", className)} {...props} />;
}

export function AlertDescription({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("mt-0.5 text-muted-foreground [&_p]:leading-relaxed", className)} {...props} />;
}
