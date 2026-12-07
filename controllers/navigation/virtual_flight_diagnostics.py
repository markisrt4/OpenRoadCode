"""Aggregate simulator and renderer timing without logging aircraft coordinates."""

import logging

from common.logging.diagnostics import ComponentLog


class VirtualFlightDiagnostics:
    """Summarize activity in ten-second windows driven by the map worker."""

    def __init__(self) -> None:
        self._log = ComponentLog("navigation.virtual_flight", "virtual_flight")
        self._start_s: float | None = None
        self._updates = 0
        self._delivered = 0
        self._missed_slots = 0
        self._max_delivery_s = 0.0

    def record(self, sampled_s: float, completed_s: float | None, *, moving: bool) -> None:
        if self._start_s is None:
            self._start_s = sampled_s
        self._updates += int(moving)
        if completed_s is not None:
            self._delivered += 1
            self._max_delivery_s = max(self._max_delivery_s, completed_s - sampled_s)
        elapsed = sampled_s - self._start_s
        if elapsed < 10:
            return
        if moving:
            self._missed_slots = max(0, round(elapsed * 10) - self._updates)
        self._log.emit(
            logging.INFO,
            "timing",
            simulation_hz=round(self._updates / elapsed, 2),
            renderer_delivery_hz=round(self._delivered / elapsed, 2),
            max_camera_delivery_ms=round(self._max_delivery_s * 1000, 1),
            estimated_missed_slots=self._missed_slots,
        )
        self._start_s = sampled_s
        self._updates = self._delivered = self._missed_slots = 0
        self._max_delivery_s = 0.0
