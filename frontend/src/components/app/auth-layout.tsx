import Link from "next/link";
import { Logo } from "@/components/brand/logo";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { authConfigured } from "@/lib/env";
import { TriangleAlert } from "lucide-react";

export function AuthLayout({ title, description, children, footer }: { title: string; description?: string; children: React.ReactNode; footer?: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex h-16 items-center px-6">
        <Logo />
      </header>
      <main id="main" className="flex flex-1 items-start justify-center px-4 pb-16 pt-6 sm:pt-16">
        <div className="w-full max-w-sm">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {description && <p className="mt-1.5 text-sm text-muted-foreground">{description}</p>}
          {!authConfigured && (
            <Alert variant="warning" className="mt-6">
              <TriangleAlert />
              <div>
                <AlertTitle>Sign-in is not configured on this server</AlertTitle>
                <AlertDescription>
                  Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY for the web app, and SUPABASE_URL for the API, then
                  restart. See the deployment guide in the README.
                </AlertDescription>
              </div>
            </Alert>
          )}
          <div className="mt-6">{children}</div>
          {footer && <div className="mt-6 text-sm text-muted-foreground">{footer}</div>}
        </div>
      </main>
      <footer className="px-6 py-6 text-xs text-subtle">
        <Link href="/" className="hover:text-foreground">
          CyberGuard
        </Link>
      </footer>
    </div>
  );
}

export function FieldError({ message }: { message?: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="text-sm text-sev-critical">
      {message}
    </p>
  );
}
