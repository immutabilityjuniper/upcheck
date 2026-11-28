"""Target interpreter/platform description and wheel tag matching."""

from __future__ import annotations

import re
import sys
import sysconfig
from dataclasses import dataclass

from packaging.tags import Tag
from packaging.utils import InvalidWheelFilename, parse_wheel_filename

_PYTHON_RE = re.compile(r"^(?:cp)?(\d)\.?(\d+)(t)?$", re.IGNORECASE)

_PLATFORM_ALIASES = {
    "any": "any",
    "win": "windows",
    "windows": "windows",
    "win32": "windows-x86",
    "win_amd64": "windows-x86_64",
    "win_arm64": "windows-arm64",
    "windows-x86_64": "windows-x86_64",
    "windows-amd64": "windows-x86_64",
    "windows-arm64": "windows-arm64",
    "windows-aarch64": "windows-arm64",
    "linux": "linux",
    "manylinux": "linux",
    "musllinux": "linux",
    "linux-x86_64": "linux-x86_64",
    "linux-amd64": "linux-x86_64",
    "manylinux-x86_64": "linux-x86_64",
    "linux-aarch64": "linux-aarch64",
    "linux-arm64": "linux-aarch64",
    "macos": "macos",
    "macosx": "macos",
    "osx": "macos",
    "darwin": "macos",
    "macos-arm64": "macos-arm64",
    "macosx-arm64": "macos-arm64",
    "macos-x86_64": "macos-x86_64",
    "macosx-x86_64": "macos-x86_64",
}

_ACCEPTED_PLATFORMS = ", ".join(sorted(set(_PLATFORM_ALIASES.values())))


@dataclass(frozen=True, slots=True)
class Target:
    """A Python version, ABI mode and platform to test against."""

    python: tuple[int, int]
    platform: str = "any"
    free_threaded: bool = False

    @property
    def label(self) -> str:
        mode = "free-threaded" if self.free_threaded else "GIL"
        return f"Python {self.python[0]}.{self.python[1]} ({mode}) on {self.platform}"

    @classmethod
    def parse(
        cls,
        python: str | None = None,
        platform: str | None = None,
        *,
        free_threaded: bool | None = None,
    ) -> Target:
        """Build a target from CLI-style strings.

        ``python`` accepts ``3.15``, ``315``, ``cp315`` and a trailing ``t``
        for free-threaded builds. ``platform`` accepts wheel-style tags
        (``win_arm64``) and friendlier names (``windows-arm64``).
        """
        if python is None:
            version = (sys.version_info.major, sys.version_info.minor)
            detected_free_threaded = _running_free_threaded()
        else:
            match = _PYTHON_RE.match(python.strip())
            if match is None:
                raise ValueError(f"cannot parse Python version {python!r}; try 3.15 or 3.15t")
            version = (int(match.group(1)), int(match.group(2)))
            detected_free_threaded = match.group(3) is not None

        if free_threaded is None:
            free_threaded = detected_free_threaded

        return cls(
            python=version,
            platform=_parse_platform(platform),
            free_threaded=free_threaded,
        )

    @classmethod
    def current(cls) -> Target:
        """Target the interpreter that is running this code."""
        return cls.parse(None, _current_platform())


def _parse_platform(platform: str | None) -> str:
    if platform is None or not platform.strip():
        return _current_platform()
    key = platform.strip().lower()
    try:
        return _PLATFORM_ALIASES[key]
    except KeyError:
        raise ValueError(
            f"unknown platform {platform!r}; expected one of: {_ACCEPTED_PLATFORMS}"
        ) from None


def _current_platform() -> str:
    machine = _machine()
    if sys.platform.startswith("win"):
        return "windows-arm64" if machine in {"arm64", "aarch64"} else "windows-x86_64"
    if sys.platform == "darwin":
        return "macos-arm64" if machine in {"arm64", "aarch64"} else "macos-x86_64"
    if sys.platform.startswith("linux"):
        return "linux-aarch64" if machine in {"arm64", "aarch64"} else "linux-x86_64"
    return "any"


def _machine() -> str:
    import platform as platform_module

    return platform_module.machine().lower()


def _running_free_threaded() -> bool:
    return bool(sysconfig.get_config_var("Py_GIL_DISABLED"))


def is_wheel_compatible(filename: str, target: Target) -> bool:
    """Return whether a wheel filename can be installed on ``target``."""
    try:
        _, _, _, tags = parse_wheel_filename(filename)
    except (InvalidWheelFilename, ValueError):
        return False
    return any(_tag_compatible(tag, target) for tag in tags)


def _tag_compatible(tag: Tag, target: Target) -> bool:
    if not _platform_compatible(tag.platform, target.platform):
        return False
    return _abi_compatible(tag, target)


def _abi_compatible(tag: Tag, target: Target) -> bool:
    abi = tag.abi
    if abi == "none":
        return tag.interpreter.startswith("py") and _py_tag_ok(tag.interpreter, target.python)

    cp = f"cp{target.python[0]}{target.python[1]}"

    if target.free_threaded:
        if abi == "abi3t":
            version = _cp_version(tag.interpreter)
            return version is not None and version <= target.python
        return abi == f"{cp}t"

    if abi == "abi3":
        version = _cp_version(tag.interpreter)
        return version is not None and version <= target.python

    # Extension modules are version-specific: cp315 wheels do not load on 3.14
    # and cp314 wheels do not load on 3.15.
    return abi == cp


def _py_tag_ok(interpreter: str, target: tuple[int, int]) -> bool:
    for part in interpreter.split("."):
        if not part.startswith("py"):
            return False
        digits = part[2:]
        if not digits.isdigit():
            return False
        version = (int(digits[0]), int(digits[1:])) if len(digits) > 1 else (int(digits), 0)
        if version > target:
            return False
    return True


def _cp_version(interpreter: str) -> tuple[int, int] | None:
    if not interpreter.startswith("cp"):
        return None
    digits = interpreter[2:].rstrip("t")
    if not digits.isdigit() or len(digits) < 2:
        return None
    return (int(digits[0]), int(digits[1:]))


def _platform_compatible(wheel_platform: str, target: str) -> bool:
    if wheel_platform == "any" or target == "any":
        return True

    if target == "windows":
        return wheel_platform.startswith("win")
    if target.startswith("windows-"):
        arch = target.split("-", 1)[1]
        return wheel_platform == {
            "x86_64": "win_amd64",
            "arm64": "win_arm64",
            "x86": "win32",
        }.get(arch, f"win_{arch}")

    if target == "linux":
        return wheel_platform.startswith(("manylinux", "musllinux", "linux_"))
    if target.startswith("linux-"):
        arch = target.split("-", 1)[1]
        if not wheel_platform.endswith(f"_{arch}"):
            return False
        return wheel_platform.startswith(("manylinux", "musllinux", "linux_"))

    if target == "macos":
        return wheel_platform.startswith("macosx")
    if target.startswith("macos-"):
        arch = target.split("-", 1)[1]
        if arch == "arm64":
            return wheel_platform.endswith("_arm64") or wheel_platform.endswith("universal2")
        return wheel_platform.endswith(f"_{arch}") or wheel_platform.endswith("universal2")

    return False
