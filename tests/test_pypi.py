"""Tests for the PyPI client and release helpers."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request

import pytest
from packaging.specifiers import SpecifierSet
from packaging.version import Version

from upcheck.pypi import (
    DistFile,
    PackageNotFound,
    Project,
    PyPIClient,
    candidate_versions,
    has_sdist,
    pick_wheel,
)
from upcheck.target import Target

PAYLOAD = {
    "info": {"name": "Demo", "version": "2.0"},
    "urls": [
        {
            "filename": "demo-2.0-py3-none-any.whl",
            "packagetype": "bdist_wheel",
            "yanked": False,
        }
    ],
    "releases": {
        "2.0": [
            {
                "filename": "demo-2.0-py3-none-any.whl",
                "packagetype": "bdist_wheel",
                "yanked": False,
            }
        ],
        "1.0": [{"filename": "demo-1.0.tar.gz", "packagetype": "sdist", "yanked": False}],
    },
}


def make_project(versions: dict[str, list[tuple[str, bool]]]) -> Project:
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
    return Project(name="pkg", latest=max(versions), releases=releases)


class FakeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._stream = io.BytesIO(json.dumps(payload).encode())

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def read(self, *args: object) -> bytes:
        return self._stream.read(*args)  # type: ignore[arg-type]


def test_candidate_versions_skips_prereleases_and_dev(tmp_path: object) -> None:
    project = make_project({"1.0": [], "1.1rc1": [], "1.5": [], "2.0.dev1": []})
    assert [str(v) for v in candidate_versions(project, SpecifierSet(""))] == ["1.5", "1.0"]
    assert [str(v) for v in candidate_versions(project, SpecifierSet(">=1.1,<2"))] == ["1.5"]
    assert candidate_versions(project, SpecifierSet(">3")) == []


def test_pick_wheel_skips_yanked_and_incompatible() -> None:
    project = make_project(
        {
            "1.0": [
                ("pkg-1.0-cp315-cp315-win_amd64.whl", False),
                ("pkg-1.0-cp315-cp315-win_arm64.whl", False),
                ("pkg-1.0-cp315-cp315-win_arm64.whl", True),
            ]
        }
    )
    picked = pick_wheel(project, Version("1.0"), Target.parse("3.15", "windows-arm64"))
    assert picked == "pkg-1.0-cp315-cp315-win_arm64.whl"


def test_pick_wheel_returns_none_without_match() -> None:
    project = make_project({"1.0": [("pkg-1.0-cp314-cp314-win_arm64.whl", False)]})
    assert pick_wheel(project, Version("1.0"), Target.parse("3.15", "windows-arm64")) is None


def test_has_sdist() -> None:
    assert has_sdist(make_project({"1.0": [("pkg-1.0.tar.gz", False)]}), Version("1.0")) is True
    assert (
        has_sdist(make_project({"1.0": [("pkg-1.0-py3-none-any.whl", False)]}), Version("1.0"))
        is False
    )
    assert has_sdist(make_project({"1.0": [("pkg-1.0.tar.gz", True)]}), Version("1.0")) is False


def test_client_parses_and_caches(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, float]] = []

    def fake_urlopen(request: urllib.request.Request, timeout: float) -> FakeResponse:
        seen.append((request.full_url, timeout))
        return FakeResponse(PAYLOAD)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    client = PyPIClient(timeout=5)

    project = client.project("Demo")
    assert project.name == "Demo"
    assert project.latest == "2.0"
    assert set(project.releases) == {"2.0", "1.0"}

    assert client.project("demo") is project
    assert len(seen) == 1
    assert seen[0][1] == 5
    assert seen[0][0].endswith("/demo/json")


def test_latest_files_come_from_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = dict(PAYLOAD)
    payload["releases"] = {
        **PAYLOAD["releases"],
        "2.0": [{"filename": "stale-2.0.tar.gz", "packagetype": "sdist", "yanked": False}],
    }

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda request, timeout: FakeResponse(payload),
    )
    project = PyPIClient().project("demo")
    assert pick_wheel(project, Version("2.0"), Target.parse("3.15", "any")) == (
        "demo-2.0-py3-none-any.whl"
    )


def test_missing_project_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(request: urllib.request.Request, timeout: float) -> FakeResponse:
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, io.BytesIO(b""))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(PackageNotFound):
        PyPIClient().project("nope")


def test_other_http_errors_propagate(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(request: urllib.request.Request, timeout: float) -> FakeResponse:
        raise urllib.error.HTTPError(request.full_url, 500, "Server Error", {}, io.BytesIO(b""))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(urllib.error.HTTPError):
        PyPIClient().project("flaky")
