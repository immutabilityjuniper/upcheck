"""Command-line interface for upcheck."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .core import ProjectSource, check_project
from .pypi import PyPIClient
from .report import render_json, render_text
from .requirements import RequirementsError
from .target import Target


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the ``upcheck`` command."""
    parser = argparse.ArgumentParser(
        prog="upcheck",
        description=(
            "Check whether a project's dependencies can install on a target "
            "Python version, ABI and platform."
        ),
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="project directory, pyproject.toml, or requirements file (default: .)",
    )
    parser.add_argument(
        "-p",
        "--python",
        dest="python_version",
        default=None,
        metavar="VERSION",
        help="target Python version, e.g. 3.15 or 3.15t (default: running interpreter)",
    )
    parser.add_argument(
        "--platform",
        default=None,
        metavar="PLATFORM",
        help=(
            "target platform: windows-arm64, windows-x86_64, linux-x86_64, "
            "linux-aarch64, macos-arm64, macos-x86_64, any "
            "(default: this machine)"
        ),
    )
    parser.add_argument(
        "--free-threaded",
        action="store_true",
        help="target a free-threaded (GIL-disabled) build",
    )
    parser.add_argument(
        "--no-sdist",
        action="store_true",
        help="treat source-only releases as blockers instead of warnings",
    )
    parser.add_argument(
        "--no-suggest",
        action="store_true",
        help="do not scan older releases for a version that has a wheel",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="emit machine-readable JSON",
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=8,
        metavar="N",
        help="concurrent PyPI requests (default: 8)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        metavar="SECONDS",
        help="per-request timeout (default: 20)",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    client: ProjectSource | None = None,
) -> int:
    """Run upcheck. Returns 0 when nothing blocks, 1 on blockers, 2 on usage errors."""
    args = build_parser().parse_args(argv)

    if args.jobs < 1:
        print("upcheck: --jobs must be at least 1", file=sys.stderr)
        return 2

    try:
        target = Target.parse(
            args.python_version,
            args.platform,
            free_threaded=True if args.free_threaded else None,
        )
    except ValueError as exc:
        print(f"upcheck: {exc}", file=sys.stderr)
        return 2

    try:
        report = check_project(
            Path(args.path),
            target,
            client=client or PyPIClient(timeout=args.timeout),
            jobs=args.jobs,
            allow_sdist=not args.no_sdist,
            suggest=not args.no_suggest,
        )
    except RequirementsError as exc:
        print(f"upcheck: {exc}", file=sys.stderr)
        return 2

    print(render_json(report) if args.json else render_text(report), end="")
    return 0 if report.ok else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
