import Link from "next/link";
import { cn } from "@/lib/utils";

/** Shield mark: a keyline shield with a measurement tick, echoing the score instrument. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden className={cn("size-6", className)}>
      <path d="M12 2.5 4 5.6v6.1c0 4.7 3.3 8.6 8 9.8 4.7-1.2 8-5.1 8-9.8V5.6L12 2.5Z" stroke="#4F8CFF" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M8.2 12.4 11 15l4.9-5.6" stroke="#E6EBF4" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Logo({ href = "/", className }: { href?: string; className?: string }) {
  return (
    <Link href={href} className={cn("inline-flex items-center gap-2 font-semibold tracking-tight text-foreground", className)}>
      <LogoMark />
      <span className="text-[17px]">CyberGuard</span>
    </Link>
  );
}
