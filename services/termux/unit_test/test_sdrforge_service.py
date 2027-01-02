# SPDX-License-Identifier: MIT
"""Contract tests for the optional SDRForge runit service profile."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from services.termux.service_manager import RunitServiceManager


def test_sdrforge_is_optional_and_profiled() -> None:
    assert "openroadcode-sdrforge" in RunitServiceManager.SERVICES
    assert "openroadcode-sdrforge" not in RunitServiceManager.CORE_STACK
    assert RunitServiceManager.PROFILE_CONFIGS["openroadcode-sdrforge"] == ("local", "simulated")


def test_missing_profile_defaults_to_simulation(tmp_path: Path) -> None:
    with patch("services.termux.service_manager.PROFILE_DIR", tmp_path):
        manager = RunitServiceManager()
        assert manager.profile("openroadcode-sdrforge") == "simulated"
        assert manager.profile("openroadcode-navigation") == "local"
        assert manager.profile("openroadcode-automotive") == "local"


def test_explicit_sdrforge_simulation_profile(tmp_path: Path) -> None:
    profile_file = tmp_path / "openroadcode-sdrforge.env"
    profile_file.write_text(
        'export OPENROADCODE_RUNTIME_PROFILE="simulated"\n',
        encoding="utf-8",
    )
    with patch("services.termux.service_manager.PROFILE_DIR", tmp_path):
        assert RunitServiceManager().profile("openroadcode-sdrforge") == "simulated"


def test_direct_hardware_profile_is_rejected(tmp_path: Path) -> None:
    with patch("services.termux.service_manager.PROFILE_DIR", tmp_path):
        with pytest.raises(ValueError, match="Android-authorized USB handoff"):
            RunitServiceManager().set_profile("openroadcode-sdrforge", "local")


@pytest.mark.parametrize("preflight_status", [0, 2])
def test_simulated_service_verifies_its_interpreter(tmp_path: Path, preflight_status: int) -> None:
    interpreter = tmp_path / "selected python"
    interpreter.write_text(
        '#!/bin/sh\nprintf "%s\n" "$*" >> "$ORC_TEST_CALLS"\n'
        'case "$2" in */dependency_revisions.py) exit "$ORC_TEST_STATUS";; esac\n'
    )
    interpreter.chmod(0o755)
    calls = tmp_path / "calls"
    root = Path(__file__).resolve().parents[3]
    result = subprocess.run(
        ["bash", root / "scripts/runit/openroadcode-sdrforge/run"],
        env={
            **os.environ,
            "HOME": str(tmp_path),
            "PROJECT_ROOT": str(root),
            "OPENROADCODE_RUNTIME_PROFILE": "simulated",
            "OPENROADCODE_PYTHON": str(interpreter),
            "ORC_TEST_STATUS": str(preflight_status),
            "ORC_TEST_CALLS": str(calls),
        },
        capture_output=True,
        check=False,
    )
    assert result.returncode == preflight_status, result.stderr
    recorded = calls.read_text().splitlines()
    assert "dependency_revisions.py check libsdrforge" in recorded[0]
    assert recorded[1:] == (
        [] if preflight_status else ["-I -m sdrforge.live_transport_server --simulate --warmup 0"]
    )
