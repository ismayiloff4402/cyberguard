// Shared by client and server code.

/** Turn an API error body into one readable sentence. */
export function errorMessage(status: number, body: unknown): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length) {
      const first = detail[0] as { msg?: string; loc?: unknown[] };
      if (first?.msg) return first.msg.replace(/^Value error, /, "");
    }
  }
  if (status === 401) return "Your session has expired. Sign in again.";
  if (status === 403) return "You do not have access to this.";
  if (status === 404) return "Not found.";
  if (status === 429) return "Too many requests. Wait a moment and try again.";
  if (status >= 500) return "The server could not complete the request. Try again shortly.";
  return `Request failed (${status}).`;
}
