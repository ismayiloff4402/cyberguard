import { NextResponse, type NextRequest } from "next/server";
import { authConfigured } from "@/lib/env";
import { getServerSupabase } from "@/lib/supabase/server";
import { safeNext } from "@/lib/safe-next";

/** Landing point for Supabase e-mail links (sign-up confirmation, password recovery). */
export async function GET(request: NextRequest) {
  const url = request.nextUrl;
  const code = url.searchParams.get("code");
  const next = safeNext(url.searchParams.get("next"));
  if (!authConfigured || !code) {
    return NextResponse.redirect(new URL("/login?error=link", request.url));
  }
  const supabase = await getServerSupabase();
  const { error } = await supabase.auth.exchangeCodeForSession(code);
  if (error) {
    return NextResponse.redirect(new URL("/login?error=link", request.url));
  }
  return NextResponse.redirect(new URL(next, request.url));
}

