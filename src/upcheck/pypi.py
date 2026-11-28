"""Minimal PyPI JSON API client and release helpers."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from .target import Target, is_wheel_compatible


class PackageNotFound(Exception):
    """The project does not exist on the index."""


@dataclass(frozen=True, slots=True)
class DistFile:
    """One file attached to a release."""

    filename: str
    packagetype: str
    yanked: bool


@dataclass(frozen=True, slots=True)
class Project:
    """The parts of the PyPI JSON response that upcheck needs."""

    name: str
    latest: str
    releases: dict[str, tuple[DistFile, ...]]


class PyPIClient:
    """Fetch and cache project metadata from a PyPI-compatible index."""

    def __init__(
        self,
        base_url: str = "https://pypi.org/pypi",
        timeout: float = 20.0,
        user_agent: str = "upcheck",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.user_agent = user_agent
        self._cache: dict[str, Project] = {}

    def project(self, name: str) -> Project:
        key = canonicalize_name(name)
        if key in self._cache:
            return self._cache[key]

        url = f"{self.base_url}/{urllib.parse.quote(key)}/json"
        # The URL is a fixed HTTPS base plus a canonicalized project name.
        request = urllib.request.Request(  # noqa: S310
            url,
            headers={"User-Agent": self.user_agent, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                payload = json.load(response)
        except urllib.error.HTTPError as exc:
            # We never read error bodies; close so the response file is released.
            exc.close()
            if exc.code == 404:
                raise PackageNotFound(name) from exc
            raise

        project = _parse_project(payload)
        self._cache[key] = project
        return project


def _parse_project(payload: dict[str, Any]) -> Project:
    info = payload.get("info") or {}
    latest = str(info.get("version") or "")
    versions: dict[str, tuple[DistFile, ...]] = {}

    for version, entries in (payload.get("releases") or {}).items():
        versions[str(version)] = tuple(_parse_file(entry) for entry in entries)

    if latest and latest in versions and payload.get("urls"):
        versions[latest] = tuple(_parse_file(entry) for entry in payload["urls"])

    return Project(
        name=str(info.get("name") or ""),
        latest=latest,
        releases=versions,
    )


def _parse_file(entry: dict[str, Any]) -> DistFile:
    return DistFile(
        filename=str(entry.get("filename") or ""),
        packagetype=str(entry.get("packagetype") or ""),
        yanked=bool(entry.get("yanked")),
    )


def candidate_versions(project: Project, specifier: SpecifierSet) -> list[Version]:
    """Every release that satisfies ``specifier``, newest first."""
    versions: list[Version] = []
    for raw in project.releases:
        try:
            version = Version(raw)
        except InvalidVersion:
            continue
        if version.is_prerelease and not specifier.prereleases:
            continue
        if specifier.contains(version):
            versions.append(version)
    versions.sort(reverse=True)
    return versions


def all_versions(project: Project) -> list[Version]:
    """Every final release, newest first."""
    versions: list[Version] = []
    for raw in project.releases:
        try:
            version = Version(raw)
        except InvalidVersion:
            continue
        if version.is_prerelease:
            continue
        versions.append(version)
    versions.sort(reverse=True)
    return versions


def pick_wheel(project: Project, version: Version, target: Target) -> str | None:
    """Return the first file installable on ``target``, if any."""
    for dist in project.releases.get(str(version), ()):
        if dist.yanked or not dist.filename.endswith(".whl"):
            continue
        if is_wheel_compatible(dist.filename, target):
            return dist.filename
    return None


def has_sdist(project: Project, version: Version) -> bool:
    """Return whether the release ships a source distribution."""
    for dist in project.releases.get(str(version), ()):
        if dist.yanked:
            continue
        if dist.packagetype == "sdist" or dist.filename.endswith((".tar.gz", ".zip")):
            return True
    return False
