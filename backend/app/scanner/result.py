from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CheckResult:
    """Raw outcome emitted by a check. Severity/status come from the scoring registry."""

    key: str
    params: dict = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)


def r(key: str, params: dict | None = None, **evidence) -> CheckResult:
    return CheckResult(key=key, params=params or {}, evidence=evidence)
