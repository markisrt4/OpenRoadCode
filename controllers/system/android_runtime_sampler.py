# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Read unprivileged Waydroid and systemd health on the diagnostics worker."""

import os
import platform
import shutil
import socket
import subprocess
from collections.abc import Callable
from pathlib import Path

from ui.system_diagnostics import AndroidRuntimeSnapshot, AndroidServiceMetrics

SERVICE = "openroadcode-waydroid.service"
PROPERTIES = (
    "LoadState,ActiveState,SubState,Result,NRestarts,StatusText,"
    "ExecMainStartTimestampMonotonic,ActiveEnterTimestampMonotonic,MemoryCurrent,CPUUsageNSec"
)


def _measure(properties: dict[str, str], key: str) -> int | None:
    try:
        value = int(properties.get(key, ""))
    except ValueError:
        return None
    return value if 0 <= value < 2**64 - 1 else None


def parse_service(output: str) -> tuple[dict[str, str], AndroidServiceMetrics]:
    """Decode systemd properties and normalize counters and timestamps to SI."""
    properties = {
        key: value
        for key, separator, value in (line.partition("=") for line in output.splitlines())
        if separator
    }
    start = _measure(properties, "ExecMainStartTimestampMonotonic")
    ready = _measure(properties, "ActiveEnterTimestampMonotonic")
    cpu = _measure(properties, "CPUUsageNSec")
    return properties, AndroidServiceMetrics(
        startup_seconds=(
            (ready - start) / 1_000_000
            if properties.get("ActiveState") == "active" and start and ready and ready >= start
            else None
        ),
        restarts=_measure(properties, "NRestarts"),
        memory_bytes=_measure(properties, "MemoryCurrent"),
        cpu_seconds=None if cpu is None else cpu / 1_000_000_000,
    )


def _read(*args: str) -> str:
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, errors="replace", check=False, timeout=0.5
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def _connectable(path: Path) -> bool:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
            channel.settimeout(0.1)
            channel.connect(str(path))
        return True
    except OSError:
        return False


class AndroidRuntimeSampler:
    """Sample the configured desktop Android backend without starting services."""

    def __init__(
        self,
        enabled: bool,
        *,
        read: Callable[..., str] = _read,
        available: Callable[[], bool] | None = None,
        connectable: Callable[[Path], bool] = _connectable,
    ) -> None:
        self._enabled = enabled
        self._read = read
        self._available = available or (
            lambda: platform.system() == "Linux" and shutil.which("waydroid") is not None
        )
        self._connectable = connectable

    def sample(self) -> AndroidRuntimeSnapshot:
        """Return runtime state, keeping unavailable metrics and readiness unknown."""
        if not self._enabled:
            return AndroidRuntimeSnapshot()
        if not self._available():
            return AndroidRuntimeSnapshot(
                enabled=True, available=False, detail="Waydroid unavailable on this host."
            )

        user, user_metrics = parse_service(
            self._read("systemctl", "--user", "show", SERVICE, "--property=" + PROPERTIES)
        )
        container, container_metrics = parse_service(
            self._read(
                "systemctl", "show", "waydroid-container.service", "--property=" + PROPERTIES
            )
        )
        runtime_state = user.get("ActiveState", "unknown")
        if user.get("SubState") == "auto-restart":
            runtime_state = "auto-restart"
        status = user.get("StatusText", "")
        running = runtime_state == "active"
        container_running = container.get("ActiveState") == "active"
        failed = user.get("Result") not in (None, "success")
        if failed:
            detail = f"{user['Result']}. Inspect the {SERVICE} journal."
        elif user.get("LoadState") != "loaded":
            detail = "User service missing or unreadable. Check Waydroid service installation."
        else:
            detail = status or "Start the Waydroid user service to initialize Android."

        audio_ready = None
        audio_sink = None
        if running and (runtime_dir := os.environ.get("XDG_RUNTIME_DIR")):
            pulse = Path(os.environ.get("PULSE_RUNTIME_PATH") or str(Path(runtime_dir) / "pulse"))
            endpoint = pulse / "native"
            audio_ready = self._connectable(endpoint)
            if audio_ready:
                audio_sink = self._read(
                    "pactl", "--server=unix:" + str(endpoint), "get-default-sink"
                )
                audio_sink = audio_sink[:100] or None
        readiness = True if running and container_running else None
        if status.startswith("Reconnecting"):
            readiness = None
        return AndroidRuntimeSnapshot(
            enabled=True,
            available=True,
            runtime_state=runtime_state,
            container_state=(
                container.get("ActiveState", "unknown")
                if container.get("LoadState") == "loaded"
                else "unavailable"
            ),
            compositor_ready=readiness,
            android_ready=readiness,
            adb_ready=readiness,
            location_ready=readiness if "location transport ready" in status else None,
            audio_socket_ready=audio_ready,
            host_audio_sink=audio_sink,
            user_service=user_metrics,
            container_service=container_metrics,
            detail=detail[:240],
        )
