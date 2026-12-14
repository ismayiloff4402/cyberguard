// Client-side input checks. The API validates everything again; these only give faster feedback.

export function passwordProblem(pw: string): string | null {
  if (pw.length < 10) return "Use at least 10 characters for your password.";
  if (pw.length > 72) return "Use at most 72 characters for your password.";
  if (!/[A-Za-z]/.test(pw) || !/[0-9]/.test(pw)) return "Use both letters and numbers in your password.";
  return null;
}

const LABEL = /^(?!-)[a-z0-9-]{1,63}(?<!-)$/;

/** Light hostname check matching the API's rules: no scheme/path, at least one dot, valid labels. */
export function normalizeDomainInput(raw: string): string {
  let v = raw.trim().toLowerCase();
  v = v.replace(/^[a-z][a-z0-9+.-]*:\/\//, "");
  v = v.split(/[/?#]/)[0];
  v = v.replace(/:\d+$/, "").replace(/\.$/, "");
  if (v.startsWith("www.") && v.split(".").length > 2) return v;
  return v;
}

export function domainProblem(raw: string): string | null {
  const v = normalizeDomainInput(raw);
  if (!v) return "Enter a domain, for example yourcompany.az.";
  if (v.length > 253) return "That domain name is too long.";
  if (/^\d{1,3}(\.\d{1,3}){3}$/.test(v) || v.includes(":")) return "Enter a domain name, not an IP address.";
  if (v.includes("@")) return "Enter the domain only, without a user name.";
  const labels = v.split(".");
  if (labels.length < 2) return "Enter a full domain, for example yourcompany.az.";
  // Allow internationalised names; the API converts them to their ASCII form.
  const ascii = labels.every((l) => LABEL.test(l) || /[^\x00-\x7f]/.test(l));
  if (!ascii) return "That does not look like a valid domain name.";
  return null;
}

export const SELECTOR_RE = /^[a-z0-9](?:[a-z0-9._-]{0,62})$/;
