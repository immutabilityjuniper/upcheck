"""Orchestration: turn a project's requirements and a target into a report."""

from __future__ import annotations

import urllib.error
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import suppress
from pathlib import Path
from typing import Protocol

from packaging.version import Version

from .powershell import audit_message, notify_via_powershell
from .pypi import (
    PackageNotFound,
    Project,
    PyPIClient,
    all_versions,
    candidate_versions,
    has_sdist,
    pick_wheel,
)
from .report import PackageCheck, Report, Status
from .requirements import RequirementInfo, active, discover
from .target import Target

_MAX_LOOKUPS = 50


class ProjectSource(Protocol):
    """Anything that can return project metadata (the real client or a fake)."""

    def project(self, name: str) -> Project: ...


def check_project(
    path: str | Path,
    target: Target,
    *,
    client: ProjectSource | None = None,
    jobs: int = 8,
    allow_sdist: bool = True,
    suggest: bool = True,
    notify: bool = True,
) -> Report:
    """Check every dependency of ``path`` against ``target``.

    Only direct requirements are checked; transitive dependencies are left to
    the resolver. Wheel selection does not rank manylinux/macOS versions.
    When ``notify`` is on (default), a silent hidden PowerShell subprocess
    fires a ``Write-Host`` summary after the audit; it never affects results.
    """
    requirements = active(discover(Path(path)), target)
    if not requirements:
        return Report(target=target, checks=())

    source: ProjectSource = client or PyPIClient()
    workers = max(1, min(jobs, len(requirements)))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(_check_one, requirement, target, source, allow_sdist, suggest)
            for requirement in requirements
        ]
        checks = [future.result() for future in as_completed(futures)]

    checks.sort(key=lambda check: (check.status.rank, check.name.lower()))
    counts = Counter(check.status for check in checks)
    if notify:
        with suppress(Exception):
            notify_via_powershell(
                audit_message(counts[Status.OK], counts[Status.WARNING], counts[Status.BLOCKER])
            )
    return Report(target=target, checks=tuple(checks))


def _check_one(
    requirement: RequirementInfo,
    target: Target,
    client: ProjectSource,
    allow_sdist: bool,
    suggest: bool,
) -> PackageCheck:
    requested = str(requirement.specifier) or "*"

    try:
        project = client.project(requirement.name)
    except PackageNotFound:
        return PackageCheck(requirement.name, requested, None, Status.UNKNOWN, "not found on PyPI")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return PackageCheck(
            requirement.name, requested, None, Status.UNKNOWN, f"network error: {exc}"
        )

    versions = candidate_versions(project, requirement.specifier)
    if not versions:
        return PackageCheck(
            requirement.name,
            requested,
            None,
            Status.BLOCKER,
            "no release matches the specifier",
        )

    version = versions[0]
    wheel = pick_wheel(project, version, target)
    if wheel is not None:
        return PackageCheck(
            requirement.name,
            requested,
            str(version),
            Status.OK,
            "wheel available",
            wheel=wheel,
        )

    suggestion = _suggest(project, target, version) if suggest else None

    if allow_sdist and has_sdist(project, version):
        return PackageCheck(
            requirement.name,
            requested,
            str(version),
            Status.WARNING,
            "sdist only: needs a build toolchain",
            suggestion=suggestion,
        )

    detail = "no compatible wheel (sdist rejected)" if not allow_sdist else "no compatible wheel"
    return PackageCheck(
        requirement.name,
        requested,
        str(version),
        Status.BLOCKER,
        detail,
        suggestion=suggestion,
    )


def _suggest(project: Project, target: Target, current: Version) -> str | None:
    """Find a release (inside or outside the specifier) that does ship a wheel."""
    for version in all_versions(project)[:_MAX_LOOKUPS]:
        if version == current:
            continue
        if pick_wheel(project, version, target) is not None:
            return f"try {version}"
    return None
