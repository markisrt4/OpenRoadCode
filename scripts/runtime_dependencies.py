# SPDX-License-Identifier: MIT
"""Verify the current OpenRoadCode interpreter before loading application code."""

import sys
from pathlib import Path

from scripts.dependency_revisions import check

ROOT = Path(__file__).resolve().parents[1]


def require_dependencies(*names: str) -> None:
    """Exit cleanly when the selected environment cannot start the application."""
    if not (ROOT / "pyproject.toml").is_file():
        print(
            f"OpenRoadCode dependency declarations are missing. Python: {sys.executable}",
            file=sys.stderr,
        )
        raise SystemExit(2)
    if not check(ROOT, names):
        raise SystemExit(2)
