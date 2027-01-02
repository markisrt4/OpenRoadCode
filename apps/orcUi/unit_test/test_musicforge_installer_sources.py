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
    if termux:
        assert "[analysis]" not in recorded
        assert not any("numpy" in line for line in recorded.splitlines() if "pip install" in line)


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


def test_explicit_stale_local_override_fails_before_pip(tmp_path):
    checkout = tmp_path / "libMusicForge"
    checkout.mkdir()
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/installers/install_libmusicforge.sh")],
        env={**os.environ, "PYTHON": "/bin/false", "LIBMUSICFORGE_SOURCE": str(checkout)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "declared revision" in result.stderr


@pytest.mark.parametrize("matching", [True, False])
def test_editable_music_checkout_must_match_pin_and_remain_unmodified(tmp_path, monkeypatch, matching):
    from scripts import dependency_revisions as revisions

    dep = declarations(ROOT)["libmusicforge"]
    status = revisions.Status(dep.name, dep.revision)
    sibling = tmp_path / "libMusicForge"
    sibling.mkdir()
    metadata = sibling / "pyproject.toml"
    metadata.write_text('[project]\nname="libmusicforge"\nversion="0.1.0"\n')
    previous = metadata.read_bytes()

    def read(path, action, *args):
        assert path == sibling.resolve()
        if action == "rev-parse":
            if args == ("--show-toplevel",):
                return str(path)
            return dep.revision if matching else "0" * 40
        if action == "status":
            return ""
        assert action == "remote"
        return "https://github.com/markisrt4/libMusicForge.git"

    monkeypatch.setattr(revisions, "git_read", read)
    status.result = revisions.compare_source(
        status, dep, {"url": sibling.as_uri(), "dir_info": {"editable": True}}
    )
    assert status.result == ("matching" if matching else "revision-mismatch")
    assert revisions.repair_policy(dep, status) == ("none" if matching else "replace-local")
    assert metadata.read_bytes() == previous
