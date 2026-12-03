"""Shared test fixtures: never spawn a real PowerShell from the test suite."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _fake_powershell_spawn(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace Popen so no test ever launches a real hidden PowerShell."""

    class FakeProcess:
        pid = 4242

    monkeypatch.setattr("upcheck.powershell.Popen", lambda *args, **kwargs: FakeProcess())
