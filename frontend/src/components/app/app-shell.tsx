"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import {
  Activity, ChevronDown, CreditCard, FileText, Globe, LayoutDashboard, LifeBuoy, LogOut, Menu, Settings, ShieldCheck,
} from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { MeProvider, useMe } from "@/components/app/me-context";
import { getSupabase } from "@/lib/supabase/client";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/domains", label: "Domains", icon: Globe },
  { href: "/monitoring", label: "Monitoring", icon: Activity },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/billing", label: "Plan and billing", icon: CreditCard },
  { href: "/settings", label: "Settings", icon: Settings },
  { href: "/support", label: "Support", icon: LifeBuoy },
];

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { me } = useMe();
  const items = me?.user.is_platform_admin ? [...NAV, { href: "/admin", label: "Administration", icon: ShieldCheck }] : NAV;
  return (
    <nav aria-label="Main" className="flex flex-col gap-0.5 px-3">
      {items.map(({ href, label, icon: Icon }) => {
        const active = pathname === href || pathname.startsWith(`${href}/`) || (href === "/domains" && pathname.startsWith("/scans"));
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={cn(
              "relative flex items-center gap-3 rounded-md px-3 py-2 text-sm text-sidebar-foreground transition-colors hover:bg-sidebar-active hover:text-foreground",
              active && "bg-sidebar-active font-medium text-foreground before:absolute before:inset-y-2 before:left-0 before:w-0.5 before:rounded-full before:bg-[#4f8cff]",
            )}
          >
            <Icon className={cn("size-4 shrink-0", active ? "text-[#8db4ff]" : "text-[#7f8aa0]")} aria-hidden />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

function PlanCard() {
  const { me } = useMe();
  if (!me) return null;
  const { usage, plan } = me;
  return (
    <div className="mx-3 rounded-md border border-sidebar-border px-3 py-3 text-xs">
      <div className="flex items-center justify-between">
        <span className="font-medium text-foreground">{plan.name} plan</span>
        {plan.code === "free" && (
          <Link href="/billing" className="text-link hover:underline">
            Upgrade
          </Link>
        )}
      </div>
      <p className="mt-1.5 text-muted-foreground">
        {usage.domains_used} of {usage.domains_limit} {usage.domains_limit === 1 ? "domain" : "domains"}
      </p>
      <p className="text-muted-foreground">
        {usage.manual_scans_used} of {usage.manual_scans_limit} manual assessments this month
      </p>
    </div>
  );
}

function UserMenu() {
  const { me } = useMe();
  const router = useRouter();
  const signOut = async () => {
    await getSupabase().auth.signOut();
    router.replace("/login");
    router.refresh();
  };
  const name = me?.user.full_name || me?.user.email || "Account";
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" className="h-9 max-w-64 gap-2 px-2">
          <span className="flex size-6 items-center justify-center rounded-full bg-[#1d2d4d] text-xs font-semibold text-[#a9c6ff]" aria-hidden>
            {name.slice(0, 1).toUpperCase()}
          </span>
          <span className="hidden truncate text-sm sm:inline">{name}</span>
          <ChevronDown className="size-4 text-muted-foreground" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuLabel>
          <span className="block truncate text-foreground">{me?.organization.name}</span>
          <span className="block truncate">{me?.user.email}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => router.push("/settings")}>
          <Settings /> Settings
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => router.push("/billing")}>
          <CreditCard /> Plan and billing
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={signOut}>
          <LogOut /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const { me } = useMe();
  return (
    <div className="min-h-dvh lg:pl-64">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-sidebar-border bg-sidebar lg:flex">
        <div className="flex h-16 items-center px-6">
          <Logo href="/dashboard" />
        </div>
        <div className="flex flex-1 flex-col justify-between overflow-y-auto pb-4 pt-2">
          <NavLinks />
          <PlanCard />
        </div>
      </aside>
      <div className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b bg-background/95 px-4 backdrop-blur supports-[backdrop-filter]:bg-background/80 sm:px-6 lg:px-8">
        <Sheet open={open} onOpenChange={setOpen}>
          <SheetTrigger asChild>
            <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu">
              <Menu />
            </Button>
          </SheetTrigger>
          <SheetContent>
            <SheetTitle className="sr-only">Menu</SheetTitle>
            <div className="flex h-16 items-center px-6">
              <Logo href="/dashboard" />
            </div>
            <div className="flex flex-1 flex-col justify-between overflow-y-auto pb-4 pt-2">
              <NavLinks onNavigate={() => setOpen(false)} />
              <PlanCard />
            </div>
          </SheetContent>
        </Sheet>
        <div className="lg:hidden">
          <Logo href="/dashboard" />
        </div>
        <p className="hidden truncate text-sm text-muted-foreground lg:block">{me?.organization.name}</p>
        <div className="ml-auto">
          <UserMenu />
        </div>
      </div>
      <main id="main" className="mx-auto w-full max-w-[1240px] px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        {children}
      </main>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <MeProvider>
      <Shell>{children}</Shell>
    </MeProvider>
  );
}
