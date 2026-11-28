"""upcheck: will your dependencies install on that Python?"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from .core import check_project
from .report import PackageCheck, Report, Status
from .target import Target

__all__ = ["PackageCheck", "Report", "Status", "Target", "__version__", "check_project"]

try:
    __version__ = version("upcheck")
except PackageNotFoundError:  # pragma: no cover - running from a raw checkout
    __version__ = "0.0.0"
