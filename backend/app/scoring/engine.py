"""Transparent 0–100 scoring.

score = max(0, 100 − Σ deductions), where each failed check deducts a fixed amount by severity:
Critical 30 · High 15 · Medium 7 · Low 3 · Informational 0. Checks that could not be run
("not assessed") never deduct points; they reduce *coverage*, which is reported separately.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.scoring.registry import CATEGORIES, SEVERITY_ORDER, SEVERITY_WEIGHTS, STATUS_ORDER, get_def

GRADE_BANDS: list[tuple[int, str]] = [(90, "A"), (80, "B"), (65, "C"), (50, "D"), (0, "F")]


def grade_for(score: int) -> str:
    for floor, grade in GRADE_BANDS:
        if score >= floor:
            return grade
    return "F"


@dataclass
class ScoredFinding:
    key: str
    check: str
    category: str
    status: str
    severity: str
    deduction: int
    sort_key: int
    params: dict = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)


@dataclass
class ScoreResult:
    score: int
    grade: str
    total_deduction: int
    severity_counts: dict[str, int]
    breakdown: dict

    def as_dict(self) -> dict:
        return {
            "score": self.score,
            "grade": self.grade,
            "total_deduction": self.total_deduction,
            "severity_counts": self.severity_counts,
            "breakdown": self.breakdown,
        }


def sort_key_for(status: str, severity: str, category: str) -> int:
    return STATUS_ORDER[status] * 100 + SEVERITY_ORDER[severity] * 10 + (CATEGORIES.index(category) if category in CATEGORIES else 9)


def materialize(raw: list) -> list[ScoredFinding]:
    """Attach registry metadata (status, severity, deduction) to raw check results."""
    out: list[ScoredFinding] = []
    seen: set[str] = set()
    for item in raw:
        d = get_def(item.key)
        if d.key in seen:  # a key is reported at most once per scan
            continue
        seen.add(d.key)
        out.append(
            ScoredFinding(
                key=d.key,
                check=d.check,
                category=d.category,
                status=d.status,
                severity=d.severity,
                deduction=d.deduction,
                sort_key=sort_key_for(d.status, d.severity, d.category),
                params=dict(item.params or {}),
                evidence=dict(item.evidence or {}),
            )
        )
    out.sort(key=lambda f: (f.sort_key, f.key))
    return out


def compute_score(findings: list[ScoredFinding]) -> ScoreResult:
    severity_counts = {s: 0 for s in SEVERITY_WEIGHTS}
    categories: dict[str, dict] = {
        c: {"deduction": 0, "failed": 0, "passed": 0, "informational": 0, "not_assessed": 0, "score": 100}
        for c in CATEGORIES
    }
    deductions: list[dict] = []
    total = 0
    for f in findings:
        cat = categories.setdefault(
            f.category, {"deduction": 0, "failed": 0, "passed": 0, "informational": 0, "not_assessed": 0, "score": 100}
        )
        if f.status == "fail":
            severity_counts[f.severity] += 1
            cat["failed"] += 1
            cat["deduction"] += f.deduction
            total += f.deduction
            deductions.append({"key": f.key, "severity": f.severity, "points": f.deduction, "category": f.category})
        elif f.status == "pass":
            cat["passed"] += 1
        elif f.status == "info":
            cat["informational"] += 1
        else:
            cat["not_assessed"] += 1
    for cat in categories.values():
        cat["score"] = max(0, 100 - cat["deduction"])
        cat["assessed"] = (cat["failed"] + cat["passed"] + cat["informational"]) > 0
    score = max(0, 100 - total)
    assessed = sum(1 for f in findings if f.status != "not_assessed")
    breakdown = {
        "method": "100 minus the sum of deductions; Critical 30, High 15, Medium 7, Low 3, Informational 0",
        "weights": SEVERITY_WEIGHTS,
        "grade_bands": [{"min": floor, "grade": g} for floor, g in GRADE_BANDS],
        "deductions": deductions,
        "categories": categories,
        "coverage": {"assessed": assessed, "total": len(findings)},
    }
    return ScoreResult(score=score, grade=grade_for(score), total_deduction=total,
                       severity_counts=severity_counts, breakdown=breakdown)
