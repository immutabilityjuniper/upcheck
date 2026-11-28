"""Tests for report rendering."""

from __future__ import annotations

import json

from upcheck.report import PackageCheck, Report, Status, render_json, render_text
from upcheck.target import Target


def report_with(*checks: PackageCheck) -> Report:
    return Report(Target.parse("3.15", "windows-arm64"), checks)


def test_render_text_groups_by_status() -> None:
    report = report_with(
        PackageCheck(
            "gamma", "==2.0", "2.0", Status.BLOCKER, "no compatible wheel", suggestion="try 1.0"
        ),
        PackageCheck("beta", ">=1", "1.2", Status.WARNING, "sdist only: needs a build toolchain"),
        PackageCheck(
            "alpha", "==1.0", "1.0", Status.OK, "wheel available", "alpha-1.0-py3-none-any.whl"
        ),
    )
    text = render_text(report)

    assert "target    Python 3.15 (GIL) on windows-arm64" in text
    assert "BLOCKERS (1)" in text
    assert "WARNINGS (1)" in text
    assert "OK (1)" in text
    assert "no compatible wheel -> try 1.0" in text
    assert "result    1 ok, 1 warnings, 1 blockers" in text
    assert text.endswith("\n")


def test_render_text_truncates_long_names() -> None:
    text = render_text(report_with(PackageCheck("a" * 40, "", "1.0", Status.OK, "wheel available")))
    assert "…" in text


def test_render_json_contains_summary_and_exit_code() -> None:
    report = report_with(
        PackageCheck("gamma", "==2.0", "2.0", Status.BLOCKER, "no compatible wheel"),
        PackageCheck("missing", "", None, Status.UNKNOWN, "not found on PyPI"),
        PackageCheck("alpha", "==1.0", "1.0", Status.OK, "wheel available", "a.whl"),
    )
    payload = json.loads(render_json(report))

    assert payload["exit_code"] == 1
    assert payload["summary"] == {"ok": 1, "warnings": 0, "blockers": 1, "unknown": 1}
    assert payload["target"] == {
        "python": "3.15",
        "free_threaded": False,
        "platform": "windows-arm64",
    }
    assert [package["name"] for package in payload["packages"]] == ["gamma", "missing", "alpha"]
    assert payload["packages"][0]["suggestion"] is None


def test_report_ok_only_cares_about_blockers() -> None:
    assert report_with(PackageCheck("b", ">=1", None, Status.WARNING, "x")).ok is True
    assert report_with(PackageCheck("u", "", None, Status.UNKNOWN, "x")).ok is True
    assert report_with(PackageCheck("g", "", None, Status.BLOCKER, "x")).ok is False
