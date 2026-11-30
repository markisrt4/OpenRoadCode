# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Native ADS-B acquisition control for ORC."""

from __future__ import annotations

import os
from collections.abc import Callable


class OrcUiAdsbControl:
    """Delegate receiver lifecycle exclusively to the managed RF coordinator."""

    def __init__(
        self,
        *,
        set_managed_tracking: Callable[[bool], bool] | None = None,
        managed_tracking: Callable[[], bool] | None = None,
    ) -> None:
        self._enabled = os.environ.get("ORC_NO_ADSB") != "1"
        self._set_managed_tracking = set_managed_tracking
        self._managed_tracking = managed_tracking

    @property
    def tracking(self) -> bool:
        return (
            self._enabled
            and self._managed_tracking is not None
            and self._managed_tracking()
        )

    @property
    def running(self) -> bool:
        return self.tracking

    @property
    def simulation(self) -> bool:
        return False

    def set_tracking(self, enabled: bool) -> bool:
        if not self._enabled:
            return False
        if self._set_managed_tracking is None:
            if enabled:
                raise RuntimeError("ADS-B requires managed SDRForge acquisition")
            return False
        return self._set_managed_tracking(enabled)

    def assert_available(self) -> None:
        if not self._enabled or self._set_managed_tracking is None:
            raise RuntimeError("Managed ADS-B acquisition is unavailable")

    def set_preferred_color_scheme(self, scheme: str) -> None:
        """Native map theme is controlled by the map runtime."""

    def configure_browser_window(
        self, *, position: tuple[int, int], size: tuple[int, int]
    ) -> None:
        """Compatibility hook until the old radio surface is removed."""

    def launch(self, display: str) -> None:
        raise RuntimeError("Open ADS-B from the native navigation map")

    def stop(self, display: str) -> None:
        """Legacy surface retirement must not stop independent tracking."""
