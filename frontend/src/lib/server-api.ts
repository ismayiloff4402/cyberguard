import { env } from "@/lib/env";
import type { Plan } from "@/lib/types";

/** Server-side base URL: inside Docker the web container reaches the API by its service name. */
const base = (process.env.INTERNAL_API_URL || env.apiUrl).replace(/\/+$/, "");

export async function fetchPublicPlans(): Promise<Plan[] | null> {
  try {
    const res = await fetch(`${base}/api/v1/public/plans`, { cache: "no-store", signal: AbortSignal.timeout(4000) });
    if (!res.ok) return null;
    return (await res.json()) as Plan[];
  } catch {
    return null;
  }
}
