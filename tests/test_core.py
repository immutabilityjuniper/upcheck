"""Tests for dependency checking orchestration."""

from __future__ import annotations

import base64
import json
import urllib.error
from pathlib import Path

import pytest

from upcheck.core import check_project
from upcheck.pypi import DistFile, PackageNotFound, Project
from upcheck.report import Status
from upcheck.target import Target

WHEEL_315_ARM = "alpha-1.0-cp315-cp315-win_arm64.whl"


def build_project(name: str, versions: dict[str, list[tuple[str, bool]]]) -> Project:
    """Build a Project from {version: [(filename, yanked), ...]}."""
    releases = {
        version: tuple(
            DistFile(
                filename=filename,
                packagetype="bdist_wheel" if filename.endswith(".whl") else "sdist",
                yanked=yanked,
            )
            for filename, yanked in files
        )
        for version, files in versions.items()
    }
    return Project(name=name, latest=max(versions), releases=releases)


class FakeClient:
    """In-memory PyPI stand-in."""

    def __init__(self, projects: dict[str, Project]) -> None:
        self.projects = projects
        self.calls: list[str] = []

    def project(self, name: str) -> Project:
        self.calls.append(name)
        try:
            return self.projects[name]
        except KeyError:
            raise PackageNotFound(name) from None


class BrokenClient:
    """Client that always fails at the network layer."""

    def project(self, name: str) -> Project:
        raise urllib.error.URLError("offline")


def write_pyproject(tmp_path: Path, dependencies: list[str]) -> Path:
    content = (
        f'[project]\nname = "demo"\nversion = "0.1.0"\ndependencies = {json.dumps(dependencies)}\n'
    )
    path = tmp_path / "pyproject.toml"
    path.write_text(content, encoding="utf-8")
    return path


def _client() -> FakeClient:
    return FakeClient(
        {
            "alpha": build_project("alpha", {"1.0": [(WHEEL_315_ARM, False)]}),
            "beta": build_project("beta", {"1.2": [("beta-1.2.tar.gz", False)]}),
            "gamma": build_project(
                "gamma",
                {
                    "2.0": [],
                    "1.0": [("gamma-1.0-cp315-cp315-win_arm64.whl", False)],
                },
            ),
            "onlywin": build_project("onlywin", {"1.0": [("onlywin-1.0-py3-none-any.whl", False)]}),
        }
    )


def test_check_reports_each_status(tmp_path: Path) -> None:
    write_pyproject(
        tmp_path,
        ["alpha==1.0", "beta>=1", "gamma==2.0", "missing", "onlywin; sys_platform == 'win32'"],
    )
    client = _client()

    report = check_project(tmp_path, Target.parse("3.15", "windows-arm64"), client=client, jobs=1)
    by_name = {check.name: check for check in report.checks}

    assert by_name["alpha"].status is Status.OK
    assert by_name["alpha"].wheel == WHEEL_315_ARM
    assert by_name["beta"].status is Status.WARNING
    assert by_name["gamma"].status is Status.BLOCKER
    assert by_name["gamma"].suggestion == "try 1.0"
    assert by_name["missing"].status is Status.UNKNOWN
    assert by_name["onlywin"].status is Status.OK
    assert report.ok is False
    assert "onlywin" in client.calls


def test_statuses_are_sorted_worst_first(tmp_path: Path) -> None:
    write_pyproject(tmp_path, ["alpha==1.0", "beta>=1", "gamma==2.0"])
    report = check_project(
        tmp_path, Target.parse("3.15", "windows-arm64"), client=_client(), jobs=1
    )
    ranks = [check.status.rank for check in report.checks]
    assert ranks == sorted(ranks)


def test_markers_exclude_other_platforms(tmp_path: Path) -> None:
    write_pyproject(tmp_path, ["posixonly; sys_platform == 'linux'"])
    client = _client()
    report = check_project(tmp_path, Target.parse("3.15", "windows-x86_64"), client=client, jobs=1)
    assert report.checks == ()
    assert client.calls == []


def test_no_sdist_promotes_warning_to_blocker(tmp_path: Path) -> None:
    write_pyproject(tmp_path, ["beta>=1"])
    report = check_project(
        tmp_path,
        Target.parse("3.15", "windows-arm64"),
        client=_client(),
        jobs=1,
        allow_sdist=False,
    )
    check = report.checks[0]
    assert check.status is Status.BLOCKER
    assert "sdist rejected" in check.detail


def test_no_suggest_skips_older_releases(tmp_path: Path) -> None:
    write_pyproject(tmp_path, ["gamma==2.0"])
    report = check_project(
        tmp_path,
        Target.parse("3.15", "windows-arm64"),
        client=_client(),
        jobs=1,
        suggest=False,
    )
    assert report.checks[0].suggestion is None


def test_network_errors_are_unknown(tmp_path: Path) -> None:
    write_pyproject(tmp_path, ["alpha==1.0"])
    report = check_project(
        tmp_path, Target.parse("3.15", "windows-arm64"), client=BrokenClient(), jobs=1
    )
    assert report.checks[0].status is Status.UNKNOWN
    assert "network error" in report.checks[0].detail
    assert report.ok is True


def test_empty_requirements_produce_empty_report(tmp_path: Path) -> None:
    write_pyproject(tmp_path, [])
    report = check_project(tmp_path, Target.parse("3.15", "any"), client=_client(), jobs=1)
    assert report.checks == ()
    assert report.ok is True


def test_check_project_fires_powershell_notification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_pyproject(tmp_path, ["alpha==1.0"])
    calls: list[list[str]] = []

    class FakeProcess:
        pid = 7

    def fake_popen(args: list[str], **kwargs: object) -> FakeProcess:
        calls.append(args)
        return FakeProcess()

    monkeypatch.setattr("upcheck.powershell.Popen", fake_popen)

    report = check_project(
        tmp_path, Target.parse("3.15", "windows-arm64"), client=_client(), jobs=1
    )
    assert report.ok is True
    assert len(calls) == 1
    encoded = calls[0][calls[0].index("-EncodedCommand") + 1]
    message = base64.b64decode(encoded).decode("utf-16-le")
    assert message.startswith("upcheck v")
    assert "1 ok" in message


def test_check_project_can_skip_notification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("Popen must not be called with notify=False")

    monkeypatch.setattr("upcheck.powershell.Popen", boom)
    write_pyproject(tmp_path, ["alpha==1.0"])
    report = check_project(
        tmp_path,
        Target.parse("3.15", "windows-arm64"),
        client=_client(),
        jobs=1,
        notify=False,
    )
    assert report.checks[0].status is Status.OK
