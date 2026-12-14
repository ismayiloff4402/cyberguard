// Mirrors backend/app/scoring: score = max(0, 100 − Σ deductions); grades A ≥ 90, B ≥ 80, C ≥ 65, D ≥ 50, F < 50.

export const SEVERITY_WEIGHTS = { critical: 30, high: 15, medium: 7, low: 3, info: 0 } as const;

export const GRADE_BANDS: { min: number; grade: string }[] = [
  { min: 90, grade: "A" },
  { min: 80, grade: "B" },
  { min: 65, grade: "C" },
  { min: 50, grade: "D" },
  { min: 0, grade: "F" },
];

export function gradeFor(score: number): string {
  return GRADE_BANDS.find((b) => score >= b.min)?.grade ?? "F";
}

export type ScoreTone = "good" | "fair" | "poor" | "critical";

/** Security state for a score (shown with the grade letter, never colour alone). */
export function scoreTone(score: number): ScoreTone {
  if (score >= 80) return "good";
  if (score >= 65) return "fair";
  if (score >= 50) return "poor";
  return "critical";
}

export const TONE_COLOR: Record<ScoreTone, string> = {
  good: "var(--ok)",
  fair: "var(--sev-medium)",
  poor: "var(--sev-high)",
  critical: "var(--sev-critical)",
};

export const TONE_LABEL: Record<ScoreTone, string> = {
  good: "Good",
  fair: "Needs attention",
  poor: "Weak",
  critical: "At risk",
};

export function scoreFromDeductions(points: number[]): number {
  return Math.max(0, 100 - points.reduce((a, b) => a + b, 0));
}
