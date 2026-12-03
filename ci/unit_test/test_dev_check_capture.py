# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""Clipboard delivery cannot change the original development-check exit status."""

import os
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize("status", [0, 7])
def test_capture_preserves_check_status_when_report_delivery_fails(
    tmp_path: Path, status: int
) -> None:
    root = Path(__file__).resolve().parents[2]
    scripts = tmp_path / "ci"
    scripts.mkdir()
    (scripts / "dev_check.sh").write_text((root / "ci/dev_check.sh").read_text())
    binaries = tmp_path / ".venv-quality/bin"
    binaries.mkdir(parents=True)
    (binaries / "activate").write_text('export PATH="$PWD/.venv-quality/bin:$PATH"\n')
    python = binaries / "python"
    python.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = ci/quality_report.py ]; then\n'
        "  echo REPORT_DELIVERY_FAILED\n"
        "  exit 99\n"
        "fi\n"
        "echo ACTUAL_CHECK_OUTPUT\n"
        f"exit {status}\n"
    )
    python.chmod(0o755)
    environment = dict(os.environ, TERMUX_VERSION="test", TMPDIR=str(tmp_path))
    environment.pop("ORC_QUALITY_CAPTURE", None)

    result = subprocess.run(
        ["bash", str(scripts / "dev_check.sh"), "--full"],
        env=environment,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )

    assert result.returncode == status
    assert "ACTUAL_CHECK_OUTPUT" in result.stdout
    assert ("REPORT_DELIVERY_FAILED" in result.stdout) == (status != 0)
    assert not list(tmp_path.glob("orc-quality.*"))
