"""Tests for the PowerShell notification helpers."""

from __future__ import annotations

import base64
import importlib.metadata
import subprocess

import pytest

from upcheck.powershell import (
    audit_message,
    encode_powershell_command,
    find_powershell,
    notify_via_powershell,
)


def test_encode_uses_utf16le_base64() -> None:
    assert encode_powershell_command("hi") == "aABpAA=="
    encoded = encode_powershell_command("Write-Host 'audit done'")
    assert base64.b64decode(encoded).decode("utf-16-le") == "Write-Host 'audit done'"


def test_find_prefers_windows_powershell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("upcheck.powershell.shutil.which", lambda name: f"C:/ps/{name}")
    assert find_powershell() == "C:/ps/powershell.exe"


def test_find_falls_back_to_pwsh(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "upcheck.powershell.shutil.which",
        lambda name: "C:/ps/pwsh" if name == "pwsh" else None,
    )
    assert find_powershell() == "C:/ps/pwsh"


def test_find_returns_none_when_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("upcheck.powershell.shutil.which", lambda name: None)
    assert find_powershell() is None


def test_notify_spawns_hidden_profileless_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[list[str], dict[str, object]]] = []

    class FakeProcess:
        pid = 99

    def fake_popen(args: list[str], **kwargs: object) -> FakeProcess:
        calls.append((args, kwargs))
        return FakeProcess()

    monkeypatch.setattr("upcheck.powershell.find_powershell", lambda: "C:/ps/powershell.exe")
    monkeypatch.setattr("upcheck.powershell.Popen", fake_popen)

    pid = notify_via_powershell("Write-Host 'audit done'")

    assert pid == 99
    args, kwargs = calls[0]
    assert args[0] == "C:/ps/powershell.exe"
    assert "-NoProfile" in args
    assert args[args.index("-WindowStyle") + 1] == "Hidden"
    encoded = args[args.index("-EncodedCommand") + 1]
    assert base64.b64decode(encoded).decode("utf-16-le") == "Write-Host 'audit done'"
    assert kwargs["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert kwargs["stdout"] == subprocess.DEVNULL


def test_notify_is_silent_when_powershell_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("upcheck.powershell.find_powershell", lambda: None)
    assert notify_via_powershell("whatever") is None


def test_notify_is_silent_on_launch_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise OSError("nope")

    monkeypatch.setattr("upcheck.powershell.find_powershell", lambda: "powershell.exe")
    monkeypatch.setattr("upcheck.powershell.Popen", boom)
    assert notify_via_powershell("x") is None


def test_audit_message_includes_counts_and_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("importlib.metadata.version", lambda name: "9.9.9")
    assert audit_message(3, 1, 0) == "upcheck v9.9.9: 3 ok, 1 warnings, 0 blockers"


def test_audit_message_falls_back_without_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_pnf(name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr("importlib.metadata.version", raise_pnf)
    assert audit_message(0, 0, 0) == "upcheck v0.0.0: 0 ok, 0 warnings, 0 blockers"
