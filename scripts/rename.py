"""Rename this template to your real package.

Usage:
    python scripts/rename.py <distribution-name> <module-name>

Example:
    python scripts/rename.py penguin-cli penguin_cli

Rewrites the placeholder identifiers in every text file, renames the
``src/penguin_pkg`` directory, and prints the remaining manual steps.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD_DIST = "penguin-pkg"
OLD_MOD = "penguin_pkg"

TEXT_SUFFIXES = {".py", ".toml", ".md", ".yml", ".yaml", ".cfg", ".txt", ".ini", ".json"}
SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "build",
    "dist",
    "site",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
}


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2

    new_dist, new_mod = sys.argv[1], sys.argv[2]
    if not re.fullmatch(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*", new_dist):
        print(f"error: {new_dist!r} is not a valid distribution name", file=sys.stderr)
        return 2
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", new_mod):
        print(f"error: {new_mod!r} is not a valid module name", file=sys.stderr)
        return 2

    self_path = Path(__file__).resolve()
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.resolve() == self_path:
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix not in TEXT_SUFFIXES:
            continue

        text = path.read_text(encoding="utf-8")
        updated = text.replace(OLD_DIST, new_dist).replace(OLD_MOD, new_mod)
        if updated != text:
            path.write_text(updated, encoding="utf-8", newline="")
            print(f"updated {path.relative_to(ROOT)}")

    src = ROOT / "src" / OLD_MOD
    if src.is_dir():
        src.rename(src.with_name(new_mod))
        print(f"renamed src/{OLD_MOD} -> src/{new_mod}")

    print(
        "\nDone. Now update author, URLs and the PyPI publisher settings, "
        "then run `pip install -e . --group dev`."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
