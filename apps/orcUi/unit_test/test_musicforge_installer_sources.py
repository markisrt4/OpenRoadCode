"""Every installer delegates Git revisions to the same declaration."""

import os
import re
import subprocess
from pathlib import Path

import pytest

from scripts.dependency_revisions import declarations

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("termux", [True, False])
def test_music_installer_verifies_the_selected_interpreter(termux, tmp_path):
    python = tmp_path / "selected python"
    python.write_text('#!/bin/sh\nprintf "%s\n" "$*" >> "$ORC_PYTHON_CALLS"\n')
    python.chmod(0o755)
    calls = tmp_path / "calls"
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/installers/install_libmusicforge.sh")],
        env={
            **os.environ,
            "PYTHON": str(python),
            "ORC_PYTHON_CALLS": str(calls),
            "LIBMUSICFORGE_SOURCE": "",
            "PREFIX": "",
            "TERMUX_VERSION": "0.118" if termux else "",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    recorded = calls.read_text()
    assert "dependency_revisions.py sync libmusicforge" in recorded
    assert "dependency_revisions.py check libmusicforge" in recorded
    assert ("installed-requirement libmusicforge" in recorded) == (not termux)
    assert ("-c import numpy" in recorded) == termux


def test_installation_paths_do_not_duplicate_git_pins():
    pins = declarations(ROOT)
    assert set(pins) == {"libnavigationforge", "libmusicforge", "libsdrforge"}
    for relative in (
        "ci/setup_quality_env.sh",
        "scripts/installers/install_python_env.sh",
        "scripts/installers/install_libmusicforge.sh",
        "scripts/installers/install_libsdrforge.sh",
        "scripts/termux/install.sh",
    ):
        script = (ROOT / relative).read_text()
        assert "dependency_revisions.py" in script
        assert not re.search(r"(?:libNavigationForge|libMusicForge|libSDRForge)\.git@", script)
