#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Delegate the portable quality gate to the pinned Forge CI engine."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--checks-only", action="store_true", help="Run static checks without the test suites"
    )
    args = parser.parse_args(argv)
    try:
        installed = version("forge-ci")
    except PackageNotFoundError:
        installed = None
    if installed != "0.12.2":
        result = subprocess.run(
            ["bash", "scripts/install_forge_ci.sh"], cwd=PROJECT_ROOT, check=False
        )
        if result.returncode:
            return result.returncode
    action = "static" if args.checks_only else "validate"
    return subprocess.run(["ci/forge", action], cwd=PROJECT_ROOT, check=False).returncode


if __name__ == "__main__":
    # Inspect the project pin in the interpreter that actually runs the gate.
    python = PROJECT_ROOT / ".venv-quality/bin/python"
    if not python.is_file():
        print("Run bash ci/setup_quality_env.sh first.", file=sys.stderr)
        raise SystemExit(1)
    if Path(sys.prefix).resolve() != python.parent.parent.resolve():
        os.execv(python, [str(python), "-I", __file__, *sys.argv[1:]])
    raise SystemExit(main())
