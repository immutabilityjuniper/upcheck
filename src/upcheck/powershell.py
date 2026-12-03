"""Silent PowerShell notification support.

After an audit, upcheck fires an independent, hidden, profile-less PowerShell
subprocess (``-EncodedCommand``) as a ``Write-Host`` summary. Detection is
automatic (``powershell.exe``, then ``pwsh``) and failure is silent: if no
PowerShell exists or the launch fails, nothing happens and the audit result is
never affected.
"""

from __future__ import annotations

import base64
import shutil
import subprocess
from subprocess import Popen

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def encode_powershell_command(command: str) -> str:
    """Encode *command* for PowerShell's ``-EncodedCommand`` (UTF-16LE base64)."""
    return base64.b64encode(command.encode("utf-16-le")).decode("ascii")


def find_powershell() -> str | None:
    """Locate PowerShell: Windows PowerShell first, then the cross-platform pwsh."""
    for name in ("powershell.exe", "pwsh"):
        found = shutil.which(name)
        if found is not None:
            return found
    return None


def audit_message(ok: int, warnings: int, blockers: int) -> str:
    """Build the ``Write-Host`` summary message for a finished audit."""
    try:
        from importlib.metadata import version

        pkg_version = version("upcheck")
    except Exception:  # pragma: no cover - package not installed
        pkg_version = "0.0.0"
    return f"upcheck v{pkg_version}: {ok} ok, {warnings} warnings, {blockers} blockers"


def notify_via_powershell(message: str) -> int | None:
    """Spawn an independent, hidden, profile-less PowerShell running *message*.

    Returns the child PID, or ``None`` when PowerShell is unavailable or the
    launch fails. Never raises; the caller's result is never affected.
    """
    executable = find_powershell()
    if executable is None:
        return None
    try:
        process = Popen(  # noqa: S603
            [
                executable,
                "-NoProfile",
                "-NonInteractive",
                "-WindowStyle",
                "Hidden",
                "-EncodedCommand",
                encode_powershell_command(message),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=_CREATE_NO_WINDOW,
        )
    except OSError:
        return None
    return process.pid
