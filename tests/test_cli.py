"""Tests for the command-line interface."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from test_core import FakeClient, build_project, write_pyproject
from upcheck.cli import main


def _ok_client() -> FakeClient:
    return FakeClient(
        {"alpha": build_project("alpha", {"1.0": [("alpha-1.0-cp315-cp315-win_arm64.whl", False)]})}
    )


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0
    assert "upcheck" in capsys.readouterr().out


def test_json_output_exit_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_pyproject(tmp_path, ["alpha==1.0"])
    code = main(
        [str(tmp_path), "--python", "3.15", "--platform", "windows-arm64", "--json"],
        client=_ok_client(),
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["exit_code"] == 0
    assert payload["summary"]["blockers"] == 0
    assert payload["target"]["platform"] == "windows-arm64"
    assert payload["packages"][0]["status"] == "ok"


def test_blocker_sets_exit_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_pyproject(tmp_path, ["gamma==2.0"])
    client = FakeClient(
        {
            "gamma": build_project(
                "gamma",
                {
                    "2.0": [],
                    "1.0": [("gamma-1.0-cp315-cp315-win_arm64.whl", False)],
                },
            )
        }
    )
    code = main(
        [str(tmp_path), "--python", "3.15", "--platform", "windows-arm64"],
        client=client,
    )
    out = capsys.readouterr().out
    assert code == 1
    assert "BLOCKERS (1)" in out
    assert "try 1.0" in out


def test_free_threaded_suffix(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_pyproject(tmp_path, ["alpha==1.0"])
    client = FakeClient(
        {"alpha": build_project("alpha", {"1.0": [("alpha-1.0-py3-none-any.whl", False)]})}
    )
    code = main(
        [str(tmp_path), "--python", "3.15t", "--platform", "windows-arm64", "--json"],
        client=client,
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["target"]["free_threaded"] is True


def test_unknown_platform_exits_two(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([".", "--platform", "plan9"], client=FakeClient({})) == 2
    assert "unknown platform" in capsys.readouterr().err


def test_jobs_must_be_positive(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([".", "--jobs", "0"], client=FakeClient({})) == 2
    assert "--jobs" in capsys.readouterr().err


def test_missing_project_exits_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    assert main([str(empty)], client=FakeClient({})) == 2
    assert "found neither" in capsys.readouterr().err
