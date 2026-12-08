# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""Target one explicitly configured Waydroid ADB device; no runtime sudo."""

import json
import math
import os
import re
import subprocess
from pathlib import Path

from ui.navigation import GeoPoint
from ui.navigation.location_sharing_if import AndroidLocationProviderIf

_ORC_TAG = "openroadcode_host_gps"
_GPS_HEADER = re.compile(r"(?m)^( +)gps provider( \[mock\])?:[ \t]*$")


def configuration_path() -> Path:
    """Return the existing local Waydroid location opt-in file."""
    return (
        Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state")))
        / "openroadcode/waydroid-location.json"
    )


def _configured_serial() -> str | None:
    try:
        value = json.loads(configuration_path().read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(value, dict) or value.get("enabled") is not True:
        return None
    serial = value.get("serial")
    if not isinstance(serial, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:_-]*", serial):
        return None
    return serial


class WaydroidLocationProvider(AndroidLocationProviderIf):
    """Verify the guest and check the mock GPS tag before each update or removal."""

    def __init__(self, serial: str | None = None) -> None:
        if serial is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:_-]*", serial):
            raise ValueError("Invalid Waydroid ADB device")
        self._fixed_serial = serial
        self._owned_serial: str | None = None

    @classmethod
    def from_config(cls) -> "WaydroidLocationProvider":
        """Track the opt-in file even when the Android service is still starting."""
        return cls()

    @staticmethod
    def _shell(serial: str, *arguments: str) -> str:
        try:
            result = subprocess.run(
                ["adb", "-s", serial, "shell", *arguments],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise RuntimeError("Android location connection failed") from error
        output = result.stdout + result.stderr
        if result.returncode != 0 or any(
            label in output for label in ("Exception", "Error:", "Unknown command")
        ):
            raise RuntimeError("Android location provider rejected the request")
        return result.stdout

    def _mock_owner(self, serial: str) -> str | None:
        # Keep identity and dump in one ADB transport. The flag is only a
        # capability marker; no location readings from the dump are retained.
        output = self._shell(serial, "getprop ro.product.model; dumpsys location")
        model, _, dump = output.partition("\n")
        if "waydroid" not in model.casefold():
            raise RuntimeError("The configured Android device is not Waydroid")
        header = _GPS_HEADER.search(dump)
        if "Location Providers:" not in dump:
            raise RuntimeError("Cannot verify Waydroid GPS provider ownership")
        if header is None:
            return None
        if header[2] is None:
            return None
        # The Android location service dumps provider fields below its header.
        for line in dump[header.end():].lstrip("\n").splitlines():
            if line.strip() and not line.startswith(header[1] + " "):
                break
            if line.strip() == f"extra attribution tags=[{_ORC_TAG}]":
                return _ORC_TAG
        return "other"

    def _command(self, serial: str, *arguments: str) -> None:
        self._shell(serial, "cmd", "location", "providers", *arguments)

    def send_location(self, point: GeoPoint, accuracy_m: float) -> None:
        serial = self._fixed_serial or _configured_serial()
        if self._owned_serial is not None and self._owned_serial != serial:
            # A retired transport may be permanently offline. Never write to
            # the old endpoint without verifying the ownership marker.
            try:
                self.clear_location()
            except RuntimeError:
                self._owned_serial = None
        if serial is None:
            raise RuntimeError("Waydroid location sharing is not configured")
        owner = self._mock_owner(serial)
        if owner == "other":
            raise RuntimeError("Another application owns the Waydroid mock GPS provider")
        if owner is None:
            self._owned_serial = serial
            self._command(
                serial,
                "add-test-provider",
                "gps",
                "--requiresSatellite",
                "--accuracy",
                "1",
                "--extraAttributionTags",
                _ORC_TAG,
            )
            try:
                self._command(serial, "set-test-provider-enabled", "gps", "true")
            except RuntimeError:
                try:
                    self.clear_location()
                except RuntimeError:
                    pass
                raise
        self._owned_serial = serial
        self._command(
            serial,
            "set-test-provider-location",
            "gps",
            "--location",
            f"{math.degrees(point.latitude_rad):.8f},{math.degrees(point.longitude_rad):.8f}",
            "--accuracy",
            str(accuracy_m),
        )

    def clear_location(self) -> None:
        if (serial := self._owned_serial) is not None:
            self.clear_owned_provider(serial)
            self._owned_serial = None

    def clear_owned_provider(self, serial: str) -> None:
        """Retire an ORC-tagged provider, including after an unclean ORC exit."""
        if self._mock_owner(serial) == _ORC_TAG:
            self._command(serial, "remove-test-provider", "gps")
