import Link from "next/link";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex h-16 items-center px-6">
        <Logo />
      </header>
      <main id="main" className="flex flex-1 flex-col items-start justify-center px-6 pb-24 sm:items-center">
        <p className="text-sm text-muted-foreground">Error 404</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight">This page does not exist</h1>
        <p className="mt-2 text-muted-foreground">The link may be out of date, or the item was deleted.</p>
        <Button asChild className="mt-6">
          <Link href="/dashboard">Go to your overview</Link>
        </Button>
      </main>
    </div>
  );
}
