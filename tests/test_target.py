"""Tests for target parsing and wheel tag matching."""

from __future__ import annotations

import pytest

from upcheck.target import Target, is_wheel_compatible


def target(python: str = "3.15", platform: str = "windows-arm64", **kwargs: bool) -> Target:
    return Target.parse(python, platform, **kwargs)


def test_version_forms() -> None:
    assert Target.parse("315", "any").python == (3, 15)
    assert Target.parse("cp315", "any").python == (3, 15)
    assert Target.parse("3.9", "any").python == (3, 9)


def test_free_threaded_detection_and_override() -> None:
    assert Target.parse("3.15t", "any").free_threaded is True
    assert Target.parse("3.15", "any").free_threaded is False
    assert Target.parse("3.15", "any", free_threaded=True).free_threaded is True
    assert Target.parse("3.15t", "any", free_threaded=False).free_threaded is False


def test_platform_aliases() -> None:
    assert Target.parse("3.15", "win_arm64").platform == "windows-arm64"
    assert Target.parse("3.15", "windows-amd64").platform == "windows-x86_64"
    assert Target.parse("3.15", "manylinux").platform == "linux"
    assert Target.parse("3.15", "macosx-arm64").platform == "macos-arm64"


def test_unknown_platform_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown platform"):
        Target.parse("3.15", "plan9")


def test_unknown_version_is_rejected() -> None:
    with pytest.raises(ValueError, match="cannot parse Python version"):
        Target.parse("three", "any")


def test_label_mentions_abi_and_platform() -> None:
    assert target().label == "Python 3.15 (GIL) on windows-arm64"
    assert target("3.15t").label == "Python 3.15 (free-threaded) on windows-arm64"


@pytest.mark.parametrize(
    ("filename", "python", "platform", "expected"),
    [
        ("pkg-1.0-cp315-cp315-win_arm64.whl", "3.15", "windows-arm64", True),
        ("pkg-1.0-cp315-cp315-win_amd64.whl", "3.15", "windows-arm64", False),
        ("pkg-1.0-cp314-cp314-win_arm64.whl", "3.15", "windows-arm64", False),
        ("pkg-1.0-cp314-abi3-win_arm64.whl", "3.15", "windows-arm64", True),
        ("pkg-1.0-py3-none-any.whl", "3.15", "windows-arm64", True),
        ("pkg-1.0-py2.py3-none-any.whl", "3.15", "windows-arm64", True),
        ("pkg-1.0-cp315-cp315-manylinux_2_17_x86_64.whl", "3.15", "linux-x86_64", True),
        ("pkg-1.0-cp315-cp315-musllinux_1_2_aarch64.whl", "3.15", "linux-aarch64", True),
        ("pkg-1.0-cp315-cp315-macosx_11_0_arm64.whl", "3.15", "macos-arm64", True),
        ("pkg-1.0-cp315-cp315-macosx_10_9_universal2.whl", "3.15", "macos-x86_64", True),
        ("pkg-1.0-cp315-cp315-win_amd64.whl", "3.15", "any", True),
    ],
)
def test_wheel_matching(filename: str, python: str, platform: str, expected: bool) -> None:
    assert is_wheel_compatible(filename, Target.parse(python, platform)) is expected


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("pkg-1.0-cp315t-cp315t-win_amd64.whl", True),
        ("pkg-1.0-cp315t-abi3t-win_amd64.whl", True),
        ("pkg-1.0-cp315-cp315-win_amd64.whl", False),
        ("pkg-1.0-cp314-abi3-win_amd64.whl", False),
        ("pkg-1.0-py3-none-any.whl", True),
    ],
)
def test_free_threaded_wheel_matching(filename: str, expected: bool) -> None:
    assert is_wheel_compatible(filename, target("3.15t", "windows-x86_64")) is expected


def test_malformed_wheel_is_ignored() -> None:
    assert is_wheel_compatible("not-a-wheel.whl", target()) is False
