"""Discover and parse project requirements."""

from __future__ import annotations

import re
import tomllib
import warnings
from dataclasses import dataclass
from pathlib import Path

from packaging.markers import Marker
from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import SpecifierSet

from .target import Target

_REQUIREMENT_FILES = (
    "requirements.txt",
    "requirements-dev.txt",
    "requirements/all.txt",
    "requirements/base.txt",
)

_INLINE_COMMENT = re.compile(r"\s+#.*$")


class RequirementsError(Exception):
    """Raised when requirements cannot be discovered or parsed."""


@dataclass(frozen=True, slots=True)
class RequirementInfo:
    """One parsed requirement."""

    name: str
    specifier: SpecifierSet
    marker: Marker | None
    raw: str


def discover(path: Path) -> list[RequirementInfo]:
    """Find and parse the requirements for a project path."""
    if path.is_file():
        if path.suffix == ".toml":
            return from_pyproject(path)
        return from_requirements(path)

    if not path.is_dir():
        raise RequirementsError(f"no such file or directory: {path}")

    pyproject = path / "pyproject.toml"
    if pyproject.is_file():
        return from_pyproject(pyproject)

    for name in _REQUIREMENT_FILES:
        candidate = path / name
        if candidate.is_file():
            return from_requirements(candidate)

    raise RequirementsError(f"found neither pyproject.toml nor requirements.txt in {path}")


def from_pyproject(path: Path) -> list[RequirementInfo]:
    """Read ``[project].dependencies`` from a pyproject.toml."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise RequirementsError(f"cannot read {path}: {exc}") from exc

    project = data.get("project")
    if not isinstance(project, dict):
        raise RequirementsError(f"{path} has no [project] table")

    dynamic = project.get("dynamic") or []
    if "dependencies" in dynamic:
        raise RequirementsError(
            "dependencies are declared dynamic; pin them in pyproject.toml "
            "or point upcheck at a requirements file"
        )

    raw = project.get("dependencies") or []
    if not isinstance(raw, list):
        raise RequirementsError(f"{path}: [project].dependencies must be an array")
    return parse_all(raw, source=str(path))


def from_requirements(path: Path) -> list[RequirementInfo]:
    """Parse a pip requirements file."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RequirementsError(f"cannot read {path}: {exc}") from exc

    lines: list[str] = []
    for raw_line in text.splitlines():
        line = _INLINE_COMMENT.sub("", raw_line).strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-"):
            # Index options, editables, constraint files and hashes are out of scope.
            continue
        if "://" in line and "@" not in line:
            warnings.warn(f"skipping direct URL requirement: {line}", stacklevel=2)
            continue
        lines.append(line)
    return parse_all(lines, source=str(path))


def parse_all(raw: list[str], *, source: str) -> list[RequirementInfo]:
    """Parse a list of PEP 508 requirement strings."""
    parsed: list[RequirementInfo] = []
    for line in raw:
        try:
            requirement = Requirement(line)
        except InvalidRequirement as exc:
            raise RequirementsError(f"{source}: invalid requirement {line!r}: {exc}") from exc
        parsed.append(
            RequirementInfo(
                name=requirement.name,
                specifier=requirement.specifier,
                marker=requirement.marker,
                raw=line,
            )
        )
    return parsed


def active(requirements: list[RequirementInfo], target: Target) -> list[RequirementInfo]:
    """Drop requirements whose environment marker excludes the target.

    With an ``any`` platform the environment is unknown, so every marker is
    kept rather than guessed.
    """
    if target.platform == "any":
        return list(requirements)
    environment = marker_environment(target)
    return [r for r in requirements if r.marker is None or r.marker.evaluate(environment)]


def marker_environment(target: Target) -> dict[str, str]:
    """Build a PEP 508 marker environment for a target."""
    if target.platform.startswith("windows"):
        os_name, sys_platform, platform_system = "nt", "win32", "Windows"
    elif target.platform.startswith("macos"):
        os_name, sys_platform, platform_system = "posix", "darwin", "Darwin"
    else:
        os_name, sys_platform, platform_system = "posix", "linux", "Linux"

    arch = target.platform.split("-", 1)[1] if "-" in target.platform else ""
    if target.platform.startswith("windows"):
        machine = {"x86_64": "AMD64", "arm64": "ARM64", "x86": "x86"}.get(arch, arch)
    else:
        machine = {"x86": "i686"}.get(arch, arch)

    version = f"{target.python[0]}.{target.python[1]}"
    return {
        "implementation_name": "cpython",
        "implementation_version": f"{version}.0",
        "os_name": os_name,
        "platform_machine": machine,
        "platform_python_implementation": "CPython",
        "platform_system": platform_system,
        "python_full_version": f"{version}.0",
        "python_version": version,
        "sys_platform": sys_platform,
        "extra": "",
    }
