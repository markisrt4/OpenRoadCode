# SPDX-License-Identifier: MIT
"""Exercise the installer guard without root privileges or Android images."""

import subprocess
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parents[1] / "waydroid_initialization.sh"


@pytest.mark.parametrize(
    ("entry", "allowed"),
    [
        ("missing", True),
        ("empty", True),
        ("empty_log", True),
        ("nonempty_log", False),
        ("images", False),
        ("empty_config", False),
        ("symlink_log", False),
        ("directory_log", False),
        ("symlink_root", False),
        ("regular_root", False),
    ],
)
def test_initialization_guard(tmp_path: Path, entry: str, allowed: bool) -> None:
    directory = tmp_path / "waydroid"
    if entry == "regular_root":
        directory.touch()
    elif entry == "symlink_root":
        directory.symlink_to(tmp_path / "missing")
    elif entry != "missing":
        directory.mkdir()
        log = directory / "waydroid.log"
        if entry == "empty_log":
            log.touch()
        elif entry == "nonempty_log":
            log.write_text("previous initialization")
        elif entry == "images":
            (directory / "images").mkdir()
        elif entry == "empty_config":
            (directory / "waydroid.cfg").touch()
        elif entry == "symlink_log":
            log.symlink_to(tmp_path / "missing")
        elif entry == "directory_log":
            log.mkdir()
    result = subprocess.run(
        [
            "bash",
            "-c",
            'sudo() { "$@"; }; source "$1"; waydroid_can_initialize "$2"',
            "guard-test",
            str(GUARD),
            str(directory),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode == 0) is allowed, result.stderr
