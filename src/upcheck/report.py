"""Result models and renderers."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum

from .target import Target


class Status(StrEnum):
    """Outcome for a single package."""

    BLOCKER = "blocker"
    WARNING = "warning"
    UNKNOWN = "unknown"
    OK = "ok"

    @property
    def rank(self) -> int:
        """Sort order: problems first."""
        return {
            Status.BLOCKER: 0,
            Status.WARNING: 1,
            Status.UNKNOWN: 2,
            Status.OK: 3,
        }[self]


@dataclass(frozen=True, slots=True)
class PackageCheck:
    """What upcheck found for one requirement."""

    name: str
    requested: str
    version: str | None
    status: Status
    detail: str
    wheel: str | None = None
    suggestion: str | None = None


@dataclass(frozen=True, slots=True)
class Report:
    """All package checks for one target."""

    target: Target
    checks: tuple[PackageCheck, ...]

    @property
    def ok(self) -> bool:
        """True when nothing blocks the upgrade."""
        return all(check.status is not Status.BLOCKER for check in self.checks)

    def counts(self) -> Counter[Status]:
        return Counter(check.status for check in self.checks)


_GROUPS = (
    (Status.BLOCKER, "BLOCKERS"),
    (Status.WARNING, "WARNINGS"),
    (Status.UNKNOWN, "UNKNOWN"),
    (Status.OK, "OK"),
)


def render_text(report: Report) -> str:
    """Render a human-readable report."""
    counts = report.counts()
    lines = [
        f"target    {report.target.label}",
        f"packages  {len(report.checks)}",
        "",
    ]

    for status, title in _GROUPS:
        group = [check for check in report.checks if check.status is status]
        if not group:
            continue
        lines.append(f"{title} ({len(group)})")
        for check in group:
            name = check.name if len(check.name) <= 26 else f"{check.name[:25]}…"
            version = check.version or "-"
            detail = check.detail
            if check.suggestion:
                detail = f"{detail} -> {check.suggestion}"
            lines.append(f"  {name:<26} {version:<12} {detail}")
        lines.append("")

    lines.append(
        f"result    {counts[Status.OK]} ok, {counts[Status.WARNING]} warnings, "
        f"{counts[Status.BLOCKER]} blockers"
    )
    return "\n".join(lines) + "\n"


def render_json(report: Report) -> str:
    """Render a machine-readable report."""
    counts = report.counts()
    payload = {
        "target": {
            "python": f"{report.target.python[0]}.{report.target.python[1]}",
            "free_threaded": report.target.free_threaded,
            "platform": report.target.platform,
        },
        "summary": {
            "ok": counts[Status.OK],
            "warnings": counts[Status.WARNING],
            "blockers": counts[Status.BLOCKER],
            "unknown": counts[Status.UNKNOWN],
        },
        "packages": [
            {
                "name": check.name,
                "requested": check.requested,
                "version": check.version,
                "status": check.status.value,
                "detail": check.detail,
                "wheel": check.wheel,
                "suggestion": check.suggestion,
            }
            for check in report.checks
        ],
        "exit_code": 0 if report.ok else 1,
    }
    return json.dumps(payload, indent=2) + "\n"
