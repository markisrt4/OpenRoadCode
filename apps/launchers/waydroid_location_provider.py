# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""Target one explicitly configured Waydroid ADB device; no runtime sudo."""

import json
import math
import os
from pathlib import Path

from forge_platform.android.adb import validate_serial
from forge_platform.android.waydroid_gps import WaydroidGps

from ui.navigation import GeoPoint
from ui.navigation.location_sharing_if import AndroidLocationProviderIf

_ORC_TAG = "openroadcode_host_gps"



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
    if not isinstance(serial, str):
        return None
    try:
        return validate_serial(serial)
    except ValueError:
        return None


class WaydroidLocationProvider(AndroidLocationProviderIf):
    """! @brief Supply ORC consent and translate navigation radians to degrees."""

    def __init__(self, serial: str | None = None) -> None:
        if serial is not None:
            validate_serial(serial)
        self._gps = WaydroidGps(
            _configured_serial if serial is None else lambda: serial, _ORC_TAG
        )

    @classmethod
    def from_config(cls) -> "WaydroidLocationProvider":
        """! @brief Recheck consent on every update, including after guest restarts."""
        return cls()

    def send_location(self, point: GeoPoint, accuracy_m: float) -> None:
        self._gps.send_location(
            math.degrees(point.latitude_rad), math.degrees(point.longitude_rad), accuracy_m
        )

    def clear_location(self) -> None:
        self._gps.clear_location()

    def clear_owned_provider(self, serial: str) -> None:
        self._gps.clear_owned_provider(serial)
