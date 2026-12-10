# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""Present a user-started, dedicated nested Weston without owning Android."""

import os
import subprocess
from pathlib import Path


WINDOW_CLASS = "Weston Compositor"


def _managed_compositor_pid(environment: dict[str, str]) -> int | None:
    runtime = environment.get("XDG_RUNTIME_DIR")
    if not runtime:
        return None
    display = environment.get("ORC_WAYDROID_DISPLAY", "wayland-orc")
    if Path(display).name != display or display in {"", ".", ".."}:
        return None
    try:
        pid = int((Path(runtime) / "openroadcode-waydroid-kiosk").read_text().strip())
        if pid <= 1 or not (Path(runtime) / display).is_socket():
            return None
        arguments = (Path("/proc") / str(pid) / "cmdline").read_bytes().split(b"\0")
    except (OSError, ValueError):
        return None
    expected = (
        b"--backend=x11-backend.so",
        b"--shell=kiosk-shell.so",
        f"--socket={display}".encode(),
    )
    return pid if all(argument in arguments for argument in expected) else None


def find_managed_window(environment: dict[str, str]) -> int | None:
    """Resolve the currently running managed kiosk, including after a restart."""
    pid = _managed_compositor_pid(environment)
    if pid is None:
        return None

    def query(*arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["xdotool", *arguments],
            env=environment,
            capture_output=True,
            text=True,
            timeout=1,
            check=False,
        )

    try:
        result = query("search", "--class", "^Weston Compositor$")
        windows = {line.strip() for line in result.stdout.splitlines() if line.strip().isdigit()}
        if result.returncode != 0 or len(windows) != 1:
            return None
        window = windows.pop()
        advertised_pid = query("getwindowpid", window).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    # Weston 13 may omit _NET_WM_PID; the marker, socket and process arguments
    # still have to agree. Recheck them before returning a window to reparent.
    if advertised_pid not in {"", str(pid)} or _managed_compositor_pid(environment) != pid:
        return None
    return int(window)


class WaydroidSurfacePlayer:
    """Implement the hosted-surface lifecycle used by BrowserMediaScreen.

    The POI launcher already requested the application. Do not call show-full-ui:
    Waydroid 1.6.2 uses it to select the whole Android desktop and reset its policy.
    Weston, its session, installed apps and navigation survive closing the panel.
    """

    window_class = WINDOW_CLASS

    def vertical_crop(self):
        """The kiosk shell has no desktop panel to trim."""
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if runtime:
            try:
                pid = int((Path(runtime) / "openroadcode-waydroid-kiosk").read_text().strip())
                command = (Path("/proc") / str(pid) / "cmdline").read_bytes().split(b"\0")
                if b"--shell=kiosk-shell.so" in command:
                    return (0, 48)
            except (OSError, ValueError):
                pass
        return (32, 48)

    def play(self, target, *, display, window_position=None, window_size=None):
        del target, window_position, window_size
        if find_managed_window(dict(os.environ, DISPLAY=display)) is None:
            raise RuntimeError(
                "Dedicated Weston surface unavailable. Check System → Android and reopen the app."
            )
        return True

    def request_theme_refresh(self):
        """Repaint ORC chrome without restarting the external Android activity."""

    def stop(self):
        """The frontend detaches the borrowed window; no Android process is owned."""
