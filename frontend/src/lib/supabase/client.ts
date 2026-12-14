"use client";

import { createBrowserClient } from "@supabase/ssr";
import type { SupabaseClient } from "@supabase/supabase-js";
import { authConfigured, env } from "@/lib/env";

let client: SupabaseClient | null = null;

/** Browser Supabase client (session kept in cookies so the proxy and server can read it). */
export function getSupabase(): SupabaseClient {
  if (!authConfigured) {
    throw new Error("Authentication is not configured. Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY.");
  }
  if (!client) {
    client = createBrowserClient(env.supabaseUrl, env.supabaseAnonKey);
  }
  return client;
}
