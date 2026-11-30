# SPDX-License-Identifier: MIT
"""!
@brief Acquire a dedicated SDRForge ADS-B instance through authenticated REST.
"""

import time
from collections.abc import Callable

from hardware_io.rf.receiver_discovery_if import ReceiverDevice
from hardware_io.rf.sdrforge_acquisition_adapter import SdrforgeAcquisitionAdapter


class SdrForgeAdsbAcquisition(SdrforgeAcquisitionAdapter):
    """Adapter for a server launched with an immutable USB serial."""

    def __init__(
        self,
        token: str,
        base_url: str,
        device_serial: str,
        ensure_ready: Callable[[], None],
        timeout: float = 35.0,
    ) -> None:
        super().__init__(token, base_url, timeout, ensure_ready=ensure_ready)
        self._serial = device_serial

    def start(self, device: ReceiverDevice) -> bool:
        """Start the dedicated server without mutating its RF configuration."""
        if not device.identity or device.serial != self._serial:
            return False
        if self._ensure_ready is not None:
            self._ensure_ready()
        status = self._request("/v1/receiver")
        if not self._released(status):
            raise RuntimeError("ADS-B receiver release is unconfirmed")
        config = self._request("/v1/rf/config")
        if config.get("mode") != "ADSB":
            raise RuntimeError("Expected dedicated ADS-B server")
        self._start_requested = True
        self._request("/v1/receiver/start", {})
        deadline = time.monotonic() + self._timeout
        while time.monotonic() < deadline:
            status = self._request("/v1/receiver")
            if status.get("startup_error"):
                raise RuntimeError(f"ADS-B startup failed: {status['startup_error']}")
            if status.get("running") is True and status.get("starting") is False:
                return True
            time.sleep(0.1)
        raise RuntimeError("ADS-B receiver startup timed out")

    def active(self, device: ReceiverDevice) -> bool:
        """Report acquisition state for the immutable receiver assignment."""
        if device.serial != self._serial:
            return False
        try:
            status = self._request("/v1/receiver")
            return status.get("running") is True and status.get("starting") is False
        except (OSError, ValueError):
            return False
