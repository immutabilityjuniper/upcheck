"""Tests for requirement discovery and marker filtering."""

from __future__ import annotations

from pathlib import Path

import pytest

from upcheck.requirements import (
    RequirementsError,
    active,
    discover,
    marker_environment,
)
from upcheck.target import Target


def write_pyproject(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "pyproject.toml"
    path.write_text(body, encoding="utf-8")
    return path


def test_pyproject_dependencies_and_markers(tmp_path: Path) -> None:
    path = write_pyproject(
        tmp_path,
        "\n".join(
            [
                "[project]",
                'name = "demo"',
                'version = "0.1.0"',
                "dependencies = [",
                '  "requests>=2",',
                "  \"uvloop; sys_platform == 'linux'\",",
                "  \"tomli; python_version < '3.11'\",",
                "]",
            ]
        ),
    )
    requirements = discover(path)
    assert [req.name for req in requirements] == ["requests", "uvloop", "tomli"]
    assert str(requirements[0].specifier) == ">=2"

    windows = active(requirements, Target.parse("3.15", "windows-x86_64"))
    assert [req.name for req in windows] == ["requests"]

    linux = active(requirements, Target.parse("3.15", "linux-x86_64"))
    assert [req.name for req in linux] == ["requests", "uvloop"]


def test_any_platform_keeps_every_marker(tmp_path: Path) -> None:
    path = write_pyproject(
        tmp_path,
        '[project]\nname = "demo"\nversion = "0.1.0"\n'
        "dependencies = [\"uvloop; sys_platform == 'linux'\"]\n",
    )
    requirements = discover(path)
    assert len(active(requirements, Target.parse("3.15", "any"))) == 1


def test_requirements_file_skips_options_and_comments(tmp_path: Path) -> None:
    path = tmp_path / "requirements.txt"
    path.write_text(
        "\n".join(
            [
                "# top level comment",
                "requests>=2  # inline comment",
                "-r other.txt",
                "--index-url https://example.invalid/simple",
                "uvloop",
                "",
            ]
        ),
        encoding="utf-8",
    )
    requirements = discover(path)
    assert [req.name for req in requirements] == ["requests", "uvloop"]


def test_directory_prefers_pyproject(tmp_path: Path) -> None:
    write_pyproject(
        tmp_path,
        '[project]\nname = "demo"\nversion = "0.1.0"\ndependencies = ["alpha"]\n',
    )
    (tmp_path / "requirements.txt").write_text("beta\n", encoding="utf-8")
    assert [req.name for req in discover(tmp_path)] == ["alpha"]


def test_directory_falls_back_to_requirements(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("beta\n", encoding="utf-8")
    assert [req.name for req in discover(tmp_path)] == ["beta"]


def test_missing_project_raises(tmp_path: Path) -> None:
    with pytest.raises(RequirementsError, match="found neither"):
        discover(tmp_path)


def test_nonexistent_path_raises(tmp_path: Path) -> None:
    with pytest.raises(RequirementsError, match="no such file"):
        discover(tmp_path / "missing")


def test_dynamic_dependencies_raise(tmp_path: Path) -> None:
    path = write_pyproject(
        tmp_path,
        '[project]\nname = "demo"\nversion = "0.1.0"\ndynamic = ["dependencies"]\n',
    )
    with pytest.raises(RequirementsError, match="dynamic"):
        discover(path)


def test_missing_project_table_raises(tmp_path: Path) -> None:
    path = write_pyproject(tmp_path, "[build-system]\nrequires = []\n")
    with pytest.raises(RequirementsError, match=r"no \[project\] table"):
        discover(path)


def test_invalid_requirement_raises(tmp_path: Path) -> None:
    path = write_pyproject(
        tmp_path,
        '[project]\nname = "demo"\nversion = "0.1.0"\ndependencies = ["pkg[extra"]\n',
    )
    with pytest.raises(RequirementsError, match="invalid requirement"):
        discover(path)


def test_invalid_toml_raises(tmp_path: Path) -> None:
    path = write_pyproject(tmp_path, "[project\n")
    with pytest.raises(RequirementsError, match="cannot read"):
        discover(path)


def test_marker_environment_values() -> None:
    windows = marker_environment(Target.parse("3.15", "windows-arm64"))
    assert windows["sys_platform"] == "win32"
    assert windows["platform_machine"] == "ARM64"
    assert windows["python_version"] == "3.15"

    linux = marker_environment(Target.parse("3.15", "linux-x86_64"))
    assert linux["sys_platform"] == "linux"
    assert linux["platform_machine"] == "x86_64"

    macos = marker_environment(Target.parse("3.15", "macos-arm64"))
    assert macos["sys_platform"] == "darwin"
    assert macos["platform_system"] == "Darwin"
