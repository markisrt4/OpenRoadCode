# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""gpsd-backed geographic position source."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from navigationforge.gnss import normalize_report

from controllers.navigation.position_source_if import PositionSourceIf, PositionStateCallback

if TYPE_CHECKING:
    from hardware_io.gps import GpsData, GpsReader


class GpsdPositionSource(PositionSourceIf):
    """Translate gpsd reports into normalized geographic position state."""

    def __init__(self, reader: GpsReader | None = None) -> None:
        if reader is None:
            from hardware_io.gps import GpsReader

            reader = GpsReader()
        self._reader = reader
        self._callback: PositionStateCallback | None = None

    def start(self, callback: PositionStateCallback) -> None:
        self._callback = callback
        self._reader.start(callback=self._gps_data_received)

    def stop(self) -> None:
        self._reader.stop()
        self._callback = None

    def _gps_data_received(self, data: GpsData) -> None:
        callback = self._callback
        if callback is None:
            return
        normalized = normalize_report(data, source="gpsd", received_at=datetime.now(timezone.utc))
        callback(normalized)
