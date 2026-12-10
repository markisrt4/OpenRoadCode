# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Resolve the development checkout label once, outside frontend widgets."""

import subprocess
from pathlib import Path


def application_name(repository: Path | None = None) -> str:
    """! @brief Resolve the application title from the current checkout, falling back to the
        product name.
    @param repository Optional checkout path used to resolve the branch displayed in the title.
    @return Product name with a branch suffix when appropriate.
    """
    repository = repository or Path(__file__).resolve().parents[3]
    base = "OpenRoadCode"
    if not (repository / ".git").exists():
        return base
    try:
        result = subprocess.run(
            ["git", "symbolic-ref", "--quiet", "--short", "HEAD"],
            cwd=repository,
            capture_output=True,
            text=True,
            timeout=1,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return base
    branch = result.stdout.strip() if result.returncode == 0 else ""
    return f"{base} [{branch}]" if branch and branch != "master" else base
