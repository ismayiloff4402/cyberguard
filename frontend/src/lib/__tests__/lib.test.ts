import { describe, expect, it } from "vitest";
import { gradeFor, scoreFromDeductions, scoreTone } from "@/lib/score";
import { formatDelta, formatInterval, formatMoney, formatRelative } from "@/lib/format";
import { domainProblem, normalizeDomainInput, passwordProblem, SELECTOR_RE } from "@/lib/validation";
import { safeNext } from "@/lib/safe-next";
import { splitCode } from "@/components/security/rich-text";
import { errorMessage } from "@/lib/api-errors";
import { groupSeries, pivotHistory, MAX_SERIES } from "@/lib/chart-data";
import { buildCsp } from "@/proxy";

describe("scoring mirrors the backend", () => {
  it("grades at the documented boundaries", () => {
    expect(gradeFor(100)).toBe("A");
    expect(gradeFor(90)).toBe("A");
    expect(gradeFor(89)).toBe("B");
    expect(gradeFor(80)).toBe("B");
    expect(gradeFor(79)).toBe("C");
    expect(gradeFor(65)).toBe("C");
    expect(gradeFor(64)).toBe("D");
    expect(gradeFor(50)).toBe("D");
    expect(gradeFor(49)).toBe("F");
    expect(gradeFor(0)).toBe("F");
  });
  it("never goes below zero", () => {
    expect(scoreFromDeductions([15, 7])).toBe(78);
    expect(scoreFromDeductions([30, 30, 30, 30])).toBe(0);
  });
  it("maps scores to a security state", () => {
    expect(scoreTone(85)).toBe("good");
    expect(scoreTone(70)).toBe("fair");
    expect(scoreTone(55)).toBe("poor");
    expect(scoreTone(10)).toBe("critical");
  });
});

describe("formatting", () => {
  it("formats deltas with a real minus sign", () => {
    expect(formatDelta(5)).toBe("+5");
    expect(formatDelta(-3)).toBe("−3");
    expect(formatDelta(0)).toBe("±0");
    expect(formatDelta(null)).toBe("");
  });
  it("names monitoring intervals", () => {
    expect(formatInterval(168)).toBe("Weekly");
    expect(formatInterval(24)).toBe("Daily");
    expect(formatInterval(72)).toBe("Every 3 days");
    expect(formatInterval(6)).toBe("Every 6 hours");
  });
  it("formats AZN amounts", () => {
    expect(formatMoney("29.00", "AZN")).toBe("29 AZN");
    expect(formatMoney("290.5", "AZN")).toBe("290.50 AZN");
  });
  it("formats relative times", () => {
    const now = new Date("2026-01-01T12:00:00Z");
    expect(formatRelative("2026-01-01T15:00:00Z", now)).toBe("in 3 hours");
    expect(formatRelative("2026-01-01T11:55:00Z", now)).toBe("5 minutes ago");
    expect(formatRelative(null, now)).toBe("—");
  });
});

describe("input validation", () => {
  it("normalises pasted URLs to a hostname", () => {
    expect(normalizeDomainInput("https://Shop.Example.AZ/path?q=1")).toBe("shop.example.az");
    expect(normalizeDomainInput("example.az.")).toBe("example.az");
    expect(normalizeDomainInput("example.az:8443")).toBe("example.az");
  });
  it("rejects IPs, single labels and junk", () => {
    expect(domainProblem("")).not.toBeNull();
    expect(domainProblem("localhost")).not.toBeNull();
    expect(domainProblem("10.0.0.1")).not.toBeNull();
    expect(domainProblem("user@example.az")).not.toBeNull();
    expect(domainProblem("-bad-.az")).not.toBeNull();
    expect(domainProblem("example.az")).toBeNull();
    expect(domainProblem("bakı.az")).toBeNull();
  });
  it("requires reasonable passwords", () => {
    expect(passwordProblem("short1")).not.toBeNull();
    expect(passwordProblem("onlyletterslong")).not.toBeNull();
    expect(passwordProblem("letters and 123")).toBeNull();
  });
  it("validates DKIM selectors", () => {
    expect(SELECTOR_RE.test("selector1")).toBe(true);
    expect(SELECTOR_RE.test("google")).toBe(true);
    expect(SELECTOR_RE.test("bad selector")).toBe(false);
    expect(SELECTOR_RE.test("../x")).toBe(false);
  });
});

describe("redirect safety", () => {
  it("only allows same-site relative paths", () => {
    expect(safeNext("/domains/1")).toBe("/domains/1");
    expect(safeNext("//evil.example")).toBe("/dashboard");
    expect(safeNext("https://evil.example")).toBe("/dashboard");
    expect(safeNext("/\\evil.example")).toBe("/dashboard");
    expect(safeNext(null)).toBe("/dashboard");
  });
});

describe("API error messages", () => {
  it("uses the API detail when present", () => {
    expect(errorMessage(402, { detail: "Your plan allows 1 domain." })).toBe("Your plan allows 1 domain.");
    expect(errorMessage(422, { detail: [{ msg: "Value error, You must confirm" }] })).toBe("You must confirm");
  });
  it("falls back to plain sentences", () => {
    expect(errorMessage(429, null)).toMatch(/Too many requests/);
    expect(errorMessage(500, "<html>")).toMatch(/server/);
  });
});

describe("chart data", () => {
  const domains = Array.from({ length: 7 }, (_, i) => ({ id: `d${i}`, hostname: `site${i}.az` }));
  it("groups at most five series and keeps colours tied to the domain", () => {
    const groups = groupSeries(domains);
    expect(groups).toHaveLength(2);
    expect(groups[0]).toHaveLength(MAX_SERIES);
    expect(groups[1][0].id).toBe("d5");
    expect(new Set(groups[0].map((s) => s.color)).size).toBe(MAX_SERIES);
  });
  it("pivots points into time-sorted rows for the visible series only", () => {
    const series = groupSeries(domains)[0];
    const rows = pivotHistory(
      [
        { domain_id: "d1", hostname: "site1.az", score: 70, date: "2026-02-01T00:00:00Z" },
        { domain_id: "d0", hostname: "site0.az", score: 90, date: "2026-01-01T00:00:00Z" },
        { domain_id: "d6", hostname: "site6.az", score: 50, date: "2026-01-15T00:00:00Z" },
        { domain_id: "d0", hostname: "site0.az", score: 95, date: "not a date" },
      ],
      series,
    );
    expect(rows).toHaveLength(2);
    expect(rows[0].d0).toBe(90);
    expect(rows[1].d1).toBe(70);
  });
});

describe("content security policy", () => {
  it("locks scripts to a nonce and forbids framing", () => {
    const csp = buildCsp("abc123", false);
    expect(csp).toContain("script-src 'self' 'nonce-abc123' 'strict-dynamic'");
    expect(csp).not.toContain("unsafe-eval");
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("object-src 'none'");
    expect(csp).toContain("upgrade-insecure-requests");
  });
  it("does not force HTTPS for a plain-HTTP local install", () => {
    expect(buildCsp("n", false, false)).not.toContain("upgrade-insecure-requests");
  });
  it("allows eval only in development", () => {
    expect(buildCsp("n", true)).toContain("'unsafe-eval'");
  });
});


describe("splitCode", () => {
  it("puts code spans at odd indexes", () => {
    expect(splitCode("Add `X-Frame-Options: DENY` or `frame-ancestors 'self'`.")).toEqual([
      "Add ",
      "X-Frame-Options: DENY",
      " or ",
      "frame-ancestors 'self'",
      ".",
    ]);
  });
  it("leaves text without backticks alone and ignores an unpaired backtick", () => {
    expect(splitCode("plain")).toEqual(["plain"]);
    expect(splitCode("a ` b")).toEqual(["a ` b"]);
  });
});
