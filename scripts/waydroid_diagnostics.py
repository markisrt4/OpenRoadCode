# SPDX-License-Identifier: MIT
"""Collect local Waydroid evidence without starting or modifying services."""

import argparse
import os
import platform
import subprocess
from pathlib import Path

from scripts.waydroid_vm import WaydroidVM

MAX_OUTPUT = 16000


def probe(arguments: tuple[str, ...]) -> str:
    """Bound command duration and displayed output; retain failure evidence."""
    try:
        result = subprocess.run(
            arguments, capture_output=True, text=True, errors="replace", timeout=8, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"Unavailable: {error}"
    return f"Exit: {result.returncode}\n{(result.stdout + result.stderr)[-MAX_OUTPUT:]}"


def tail(path: Path) -> str:
    """Read only the end of an existing diagnostic log."""
    try:
        with path.open("rb") as stream:
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - MAX_OUTPUT))
            return stream.read(MAX_OUTPUT).decode(errors="replace")
    except OSError as error:
        return f"Unavailable: {error}"


def collect(*, include_logs: bool = False) -> None:
    """Print a snapshot; potentially sensitive raw logs require explicit opt-in."""
    vm = WaydroidVM()
    print(f"Host: {platform.machine()} {platform.release()}")
    try:
        print(f"Kernel page size: {os.sysconf('SC_PAGE_SIZE')}")
    except (OSError, ValueError) as error:
        print(f"Kernel page size unavailable: {error}")
    for path in (
        Path("/dev/binder"),
        Path("/dev/hwbinder"),
        Path("/dev/vndbinder"),
        Path("/dev/binderfs"),
        Path("/dev/dri/renderD128"),
        vm.runtime / vm.display,
    ):
        print(f"{path.name}: {'present' if path.exists() else 'absent'}")
    try:
        print(f"Dedicated compositor ready: {vm.display_ready()}")
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"Compositor check unavailable: {error}")
    commands = [
        ("waydroid", "status"),
        (
            "systemctl",
            "--user",
            "show",
            "openroadcode-waydroid.service",
            "--property=ActiveState,SubState,Result,NRestarts,StatusText,"
            "ExecMainStartTimestampMonotonic,ActiveEnterTimestampMonotonic,"
            "MemoryCurrent,CPUUsageNSec",
        ),
        ("systemctl", "--user", "is-active", "openroadcode-ui.service"),
        ("systemctl", "is-active", "waydroid-container.service"),
        ("sudo", "-n", "lxc-info", "-P", "/var/lib/waydroid/lxc", "-n", "waydroid", "-sH"),
        ("sudo", "-n", "waydroid", "shell", "--", "getprop", "sys.boot_completed"),
        ("sudo", "-n", "waydroid", "shell", "--", "service", "check", "activity"),
    ]
    if include_logs:
        commands.extend(
            [
                (
                    "journalctl",
                    "--user",
                    "-u",
                    "openroadcode-waydroid.service",
                    "-n",
                    "80",
                    "--no-pager",
                ),
                (
                    "sudo",
                    "-n",
                    "journalctl",
                    "-b",
                    "_SYSTEMD_USER_UNIT=openroadcode-waydroid.service",
                    "-n",
                    "80",
                    "--no-pager",
                ),
                (
                    "sudo",
                    "-n",
                    "journalctl",
                    "-b",
                    "-u",
                    "waydroid-container.service",
                    "-n",
                    "80",
                    "--no-pager",
                ),
                (
                    "sudo",
                    "-n",
                    "waydroid",
                    "shell",
                    "--",
                    "logcat",
                    "-d",
                    "-b",
                    "crash",
                    "-t",
                    "100",
                ),
                ("sudo", "-n", "journalctl", "-k", "-b", "-n", "100", "--no-pager"),
            ]
        )
    for arguments in commands:
        print(f"\n=== {' '.join(arguments)} ===\n{probe(arguments)}")
    if include_logs:
        for path in (
            vm.log_dir / "weston.log",
            vm.log_dir / "session.log",
            Path("/var/lib/waydroid/waydroid.log"),
        ):
            print(f"\n=== {path.name} ===\n{tail(path)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-logs", action="store_true", help="Include private raw logs")
    args = parser.parse_args()
    collect(include_logs=args.include_logs)


if __name__ == "__main__":
    main()
