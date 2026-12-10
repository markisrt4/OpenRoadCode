# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Native ADS-B acquisition control for ORC."""

from __future__ import annotations

import os
from collections.abc import Callable


class OrcUiAdsbControl:
    """! @brief Delegate receiver lifecycle exclusively to the managed RF coordinator."""

    def __init__(
        self,
        *,
        set_managed_tracking: Callable[[bool], bool] | None = None,
        managed_tracking: Callable[[], bool] | None = None,
    ) -> None:
        """! @brief Bind the managed RF tracking callbacks and read the process ADS-B policy.
        @param self Instance of OrcUiAdsbControl.
        @param set_managed_tracking Optional coordinator callback requesting a tracking change.
        @param managed_tracking Optional coordinator callback reporting whether tracking is
            active.
        """
        self._enabled = os.environ.get("ORC_NO_ADSB") != "1"
        self._set_managed_tracking = set_managed_tracking
        self._managed_tracking = managed_tracking

    @property
    def tracking(self) -> bool:
        """! @brief Report whether managed ADS-B tracking is enabled and active.
        @param self Instance of OrcUiAdsbControl.
        @return Whether the coordinator reports active tracking and ADS-B is enabled.
        """
        return self._enabled and self._managed_tracking is not None and self._managed_tracking()

    @property
    def running(self) -> bool:
        """! @brief Expose managed ADS-B tracking through the compatibility running flag.
        @param self Instance of OrcUiAdsbControl.
        @return Whether managed ADS-B tracking is active.
        """
        return self.tracking

    @property
    def simulation(self) -> bool:
        """! @brief Expose the compatibility simulation flag for the native receiver.
        @param self Instance of OrcUiAdsbControl.
        @return Always False because the adapter delegates to managed acquisition.
        """
        return False

    def set_tracking(self, enabled: bool) -> bool:
        """! @brief Request a tracking change through the managed RF coordinator.
        @param self Instance of OrcUiAdsbControl.
        @param enabled True to enable tracking or False to release managed tracking.
        @return The coordinator's result, or False if tracking is disabled or unavailable on
            stop.
        @exception RuntimeError Enabling tracking requires a managed acquisition callback.
        """
        if not self._enabled:
            return False
        if self._set_managed_tracking is None:
            if enabled:
                raise RuntimeError("ADS-B requires managed SDRForge acquisition")
            return False
        return self._set_managed_tracking(enabled)

    def assert_available(self) -> None:
        """! @brief Check that ADS-B is enabled and configured for managed acquisition.
        @param self Instance of OrcUiAdsbControl.
        @exception RuntimeError Managed acquisition is disabled or has no tracking callback.
        """
        if not self._enabled or self._set_managed_tracking is None:
            raise RuntimeError("Managed ADS-B acquisition is unavailable")

    def set_preferred_color_scheme(self, scheme: str) -> None:
        """! @brief Leave native map theming to the map runtime.
        @param self Instance of OrcUiAdsbControl.
        @param scheme Legacy color-scheme request, ignored here.
        """

    def configure_browser_window(self, *, position: tuple[int, int], size: tuple[int, int]) -> None:
        """! @brief Accept legacy browser placement while the native map owns presentation.
        @param self Instance of OrcUiAdsbControl.
        @param position Legacy X11 origin in pixels, ignored here.
        @param size Legacy window width and height in pixels, ignored here.
        """

    def launch(self, display: str) -> None:
        """! @brief Reject attempts to launch the retired ADS-B browser surface.
        @param self Instance of OrcUiAdsbControl.
        @param display Legacy X11 display identifier, ignored here.
        @exception RuntimeError Callers must open ADS-B from the native navigation map.
        """
        raise RuntimeError("Open ADS-B from the native navigation map")

    def stop(self, display: str) -> None:
        """! @brief Leave independent managed tracking active when a legacy surface closes.
        @param self Instance of OrcUiAdsbControl.
        @param display Legacy X11 display identifier, ignored here.
        """
