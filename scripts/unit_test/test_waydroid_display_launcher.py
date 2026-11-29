# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
import json
import os
import socket
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "development/debian/start_waydroid_display.sh"
pytestmark = pytest.mark.skipif(os.geteuid() == 0, reason="launcher requires a desktop user")


@pytest.mark.parametrize("exit_code", [0, 3])
@pytest.mark.parametrize("native", [False, True])
def test_kiosk_marker_is_cleaned_even_after_startup_failure(tmp_path, exit_code, native):
    executable = tmp_path / "weston"
    executable.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
Path(os.environ['ORC_TEST_KIOSK_ARGS']).write_text(json.dumps(sys.argv[1:]))
sys.exit(int(os.environ['ORC_TEST_KIOSK_EXIT']))
""")
    executable.chmod(0o755)
    record = tmp_path / "arguments.json"
    env = dict(
        os.environ,
        DISPLAY=":93",
        XDG_RUNTIME_DIR=str(tmp_path),
        PATH=str(tmp_path) + os.pathsep + os.environ["PATH"],
        ORC_TEST_KIOSK_ARGS=str(record),
        ORC_TEST_KIOSK_EXIT=str(exit_code),
    )
    env.pop("WAYLAND_DISPLAY", None)
    env["ORC_WAYDROID_DISPLAY"] = "wayland-orc"
    with socket.socket(socket.AF_UNIX) as parent:
        if native:
            parent.bind(str(tmp_path / "wayland-0"))
            parent.listen()
            env["WAYLAND_DISPLAY"] = "wayland-0"
        result = subprocess.run(
            ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=5
        )
    assert result.returncode == exit_code
    arguments = json.loads(record.read_text())
    assert "--shell=kiosk-shell.so" in arguments
    assert "--socket=wayland-orc" in arguments
    backend = "wayland" if native else "x11"
    assert f"--backend={backend}-backend.so" in arguments
    assert not (tmp_path / "openroadcode-waydroid-kiosk").exists()


def test_launcher_refuses_an_existing_compositor_socket(tmp_path):
    (tmp_path / "wayland-orc").touch()
    env = dict(os.environ, DISPLAY=":93", XDG_RUNTIME_DIR=str(tmp_path))
    env.pop("WAYLAND_DISPLAY", None)
    env["ORC_WAYDROID_DISPLAY"] = "wayland-orc"
    result = subprocess.run(
        ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=5
    )
    assert result.returncode != 0
    assert "socket is in use" in result.stderr
