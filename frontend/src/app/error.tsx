"use client";

import { Button } from "@/components/ui/button";

export default function GlobalError({ reset, error }: { reset: () => void; error: Error & { digest?: string } }) {
  return (
    <main id="main" className="flex min-h-dvh flex-col items-start justify-center px-6 sm:items-center">
      <h1 className="text-2xl font-semibold">Something went wrong</h1>
      <p className="mt-2 text-muted-foreground">The page could not be displayed. Try again, and contact support if it keeps happening.</p>
      {error.digest && <p className="mt-1 font-mono text-xs text-subtle">Reference {error.digest}</p>}
      <Button className="mt-6" onClick={reset}>
        Try again
      </Button>
    </main>
  );
}
