"""Waydroid-backed Android application launcher."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass


class WaydroidLauncherError(RuntimeError):
    """Raised when Waydroid cannot satisfy an application request."""


@dataclass(frozen=True)
class AndroidApp:
    """An Android application exposed by Waydroid."""

    name: str
    package: str


class WaydroidLauncher:
    """Start and inspect Android applications exposed by Waydroid."""

    def __init__(self, executable: str = "waydroid") -> None:
        self._executable = executable

    def is_available(self) -> bool:
        if shutil.which(self._executable) is None:
            return False

        try:
            result = subprocess.run(
                [self._executable, "status"],
                check=False,
                capture_output=True,
                text=True,
                timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False

        return result.returncode == 0

    def list_apps(self) -> tuple[AndroidApp, ...]:
        result = self._run("app", "list")
        if any(
            message in (result.stdout + result.stderr).casefold()
            for message in (
                "failed to access",
                "not running",
                "session is stopped",
                "not initialized",
            )
        ):
            raise WaydroidLauncherError("Waydroid app availability could not be read")
        apps: list[AndroidApp] = []
        name: str | None = None
        package: str | None = None

        for raw_line in result.stdout.splitlines():
            line = raw_line.strip()
            if line.startswith("Name:"):
                name = line.partition(":")[2].strip()
            elif line.startswith("packageName:"):
                package = line.partition(":")[2].strip()

            if name and package:
                apps.append(AndroidApp(name=name, package=package))
                name = None
                package = None

        return tuple(apps)

    def launch_app(self, package: str) -> None:
        package = package.strip()
        if not package:
            raise ValueError("Android package name must not be empty")
        self._require_running_session()
        result = self._run("app", "launch", package)
        self._check_session_response(result)

    def launch_uri(self, uri: str) -> None:
        """Use Waydroid's session service for an Android VIEW deep link."""
        self._require_running_session()
        result = self._run("app", "intent", "android.intent.action.VIEW", uri)
        self._check_session_response(result)

    def _require_running_session(self) -> None:
        # The Waydroid CLI may start its own session if app launch is invoked
        # before the managed session exists. Leave startup to the runtime owner.
        status = self._run("status").stdout
        if not re.search(r"(?mi)^Session:[ \t]*RUNNING[ \t]*$", status):
            raise WaydroidLauncherError("Waydroid session is unavailable or still starting")

    @staticmethod
    def _check_session_response(result: subprocess.CompletedProcess[str]) -> None:
        output = (result.stdout + result.stderr).casefold()
        if any(
            message in output
            for message in (
                "failed to access",
                "not running",
                "session is stopped",
                "not initialized",
                "starting waydroid session",
            )
        ):
            raise WaydroidLauncherError("Waydroid session is unavailable")

    def stop_app(self, package: str) -> None:
        """Explicit user close, targeted to this local Waydroid instance only."""
        status = self._run("status").stdout
        address = re.search(r"^\s*IP address:\s*(\d+\.\d+\.\d+\.\d+)\s*$", status, re.MULTILINE)
        if address is None:
            raise WaydroidLauncherError("The local Waydroid session has no IP address")
        self._run("adb", "connect")
        serial = address[1] + ":5555"
        try:
            model = subprocess.run(
                ["adb", "-s", serial, "shell", "getprop", "ro.product.model"],
                capture_output=True,
                text=True,
                timeout=5,
                check=True,
            )
            if "waydroid" not in model.stdout.casefold():
                raise WaydroidLauncherError("The selected device is not Waydroid")
            result = subprocess.run(
                ["adb", "-s", serial, "shell", "am", "force-stop", package],
                capture_output=True,
                text=True,
                timeout=5,
                check=True,
            )
            if (
                "Exception" in result.stdout + result.stderr
                or "Error:" in result.stdout + result.stderr
            ):
                raise WaydroidLauncherError("Android refused to stop the requested app")
        except (OSError, subprocess.SubprocessError) as error:
            raise WaydroidLauncherError(
                "Could not stop the app in the local Waydroid session"
            ) from error

    def _run(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        if shutil.which(self._executable) is None:
            raise WaydroidLauncherError(f"Waydroid executable not found: {self._executable}")

        try:
            result = subprocess.run(
                [self._executable, *arguments],
                check=False,
                capture_output=True,
                text=True,
                timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise WaydroidLauncherError(f"Waydroid request failed: {exc}") from exc
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "unknown error"
            raise WaydroidLauncherError(f"Waydroid command failed ({result.returncode}): {detail}")
        return result
