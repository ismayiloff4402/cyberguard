"""Change detection between two scans of the same domain."""
from __future__ import annotations


def _failures(findings) -> dict[str, object]:
    return {f.key: f for f in findings if f.status == "fail"}


def compare_findings(previous, current, previous_score: int | None, current_score: int | None) -> dict:
    prev_fail = _failures(previous)
    cur_fail = _failures(current)
    prev_checks = {f.check: f for f in previous}
    new = [k for k in cur_fail if k not in prev_fail]
    resolved = [k for k in prev_fail if k not in cur_fail]
    # Only count a resolution if the check was actually assessed again
    cur_checks = {f.check for f in current if f.status != "not_assessed"}
    resolved = [k for k in resolved if prev_fail[k].check in cur_checks]
    worsened = []
    for k in new:
        prev = prev_checks.get(cur_fail[k].check)
        if prev is not None and prev.status == "fail":
            worsened.append(k)
    delta = None if previous_score is None or current_score is None else current_score - previous_score
    return {
        "previous_score": previous_score,
        "score_delta": delta,
        "new_issues": [{"key": k, "severity": cur_fail[k].severity} for k in new],
        "resolved_issues": [{"key": k, "severity": prev_fail[k].severity} for k in resolved],
        "changed_checks": worsened,
        "unchanged_issue_count": len([k for k in cur_fail if k in prev_fail]),
    }
