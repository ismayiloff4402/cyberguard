"use client";

import useSWR, { type SWRConfiguration } from "swr";
import { authConfigured, env } from "@/lib/env";
import { getSupabase } from "@/lib/supabase/client";
import { errorMessage } from "@/lib/api-errors";

export { errorMessage };

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function accessToken(): Promise<string | null> {
  if (!authConfigured) return null;
  const { data } = await getSupabase().auth.getSession();
  return data.session?.access_token ?? null;
}

type Query = Record<string, string | number | boolean | null | undefined>;

export function buildUrl(path: string, query?: Query): string {
  const url = new URL(`${env.apiUrl}/api/v1${path}`);
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
    }
  }
  return url.toString();
}

async function rawRequest(path: string, init: RequestInit & { query?: Query } = {}): Promise<Response> {
  const token = await accessToken();
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  let res: Response;
  try {
    res = await fetch(buildUrl(path, init.query), { ...init, headers, cache: "no-store", credentials: "omit" });
  } catch {
    throw new ApiError(0, "Cannot reach the CyberGuard API. Check your connection and try again.");
  }
  if (res.status === 401 && typeof window !== "undefined" && token) {
    // Token rejected (expired or revoked): a full page load to sign-in clears any stale client state.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- deliberate full reload outside React
    window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
  }
  return res;
}

export async function api<T>(path: string, init: { method?: string; body?: unknown; query?: Query } = {}): Promise<T> {
  const res = await rawRequest(path, {
    method: init.method ?? "GET",
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
    query: init.query,
  });
  if (res.status === 204) return undefined as T;
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }
  if (!res.ok) throw new ApiError(res.status, errorMessage(res.status, body));
  return body as T;
}

/** Download a PDF (or any file) that needs the bearer token. */
export async function downloadFile(path: string, query: Query, fallbackName: string): Promise<void> {
  const res = await rawRequest(path, { query });
  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      body = null;
    }
    throw new ApiError(res.status, errorMessage(res.status, body));
  }
  const blob = await res.blob();
  const disposition = res.headers.get("Content-Disposition") || "";
  const match = /filename="([^"]+)"/.exec(disposition);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = match?.[1] || fallbackName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** SWR hook for GET endpoints. Pass null as the path to skip fetching. */
export function useApi<T>(path: string | null, config?: SWRConfiguration<T, ApiError>) {
  return useSWR<T, ApiError>(path, (p: string) => api<T>(p), { revalidateOnFocus: false, ...config });
}
