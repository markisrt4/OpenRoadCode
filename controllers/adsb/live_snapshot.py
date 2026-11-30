# SPDX-License-Identifier: MIT
"""!
@brief Validate native ADS-B telemetry before updating the aircraft overlay.
"""

from collections.abc import Callable, Mapping
from math import isfinite, pi
from time import monotonic

from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.navigation.map_ui_if import GeoPoint


def _number(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if isfinite(value):
            return float(value)
    return None


def _scaled(value: object, factor: float) -> float | None:
    number = _number(value)
    return None if number is None else number * factor


def _aircraft(raw: Mapping[str, object]) -> AircraftPoint:
    icao = raw.get("icao")
    if not isinstance(icao, str) or len(icao) != 6:
        raise ValueError("Invalid aircraft ICAO")
    if any(char not in "0123456789ABCDEF" for char in icao.upper()):
        raise ValueError("Invalid aircraft ICAO")
    lat = _number(raw.get("latitude"))
    lon = _number(raw.get("longitude"))
    position = None
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
        position = GeoPoint(
            lat * pi / 180,
            lon * pi / 180,
            _scaled(raw.get("altitude_ft"), 0.3048),
        )
    callsign = raw.get("callsign")
    return AircraftPoint(
        icao=icao.upper(),
        position=position,
        callsign=callsign if isinstance(callsign, str) else None,
        speed_m_s=_scaled(raw.get("speed_kt"), 1852 / 3600),
        heading_rad=_scaled(raw.get("heading_deg"), pi / 180),
        vertical_speed_m_s=_scaled(raw.get("vertical_rate_fpm"), 0.3048 / 60),
        last_seen=_number(raw.get("last_seen")),
    )


class LiveAircraftSnapshots:
    """!
    @brief Maintain ordered full snapshots on the consumer thread.
    """

    def __init__(
        self,
        publish: Callable[[tuple[AircraftPoint, ...]], None],
        *,
        timeout: float = 5.0,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        """!
        @brief Initialize snapshot delivery and local freshness tracking.
        @param self Current instance.
        @param publish Aircraft overlay update callback.
        @param timeout Local freshness timeout in seconds.
        @param clock Local monotonic clock.
        """
        if not isfinite(timeout) or timeout <= 0:
            raise ValueError("Invalid snapshot timeout")
        self._publish = publish
        self._timeout = timeout
        self._clock = clock
        self._publisher: str | None = None
        self._sequence = 0
        self._retired: set[str] = set()
        self._last_received: float | None = None

    def accept(self, payload: Mapping[str, object]) -> bool:
        """!
        @brief Apply a valid, newer full snapshot.
        @param self Current instance.
        @param payload Versioned SDRForge snapshot envelope.
        @return Whether the snapshot was accepted.
        """
        publisher = payload.get("publisher_id")
        sequence = payload.get("sequence")
        running = payload.get("running")
        records = payload.get("aircraft")
        if (
            type(payload.get("schema_version")) is not int
            or payload.get("schema_version") != 1
            or not isinstance(publisher, str)
            or not publisher
            or not isinstance(sequence, int)
            or isinstance(sequence, bool)
            or sequence < 1
            or not isinstance(running, bool)
            or not isinstance(records, (list, tuple))
            or publisher in self._retired
        ):
            return False
        if publisher == self._publisher and sequence <= self._sequence:
            return False
        try:
            aircraft = tuple(
                _aircraft(record) for record in records if isinstance(record, dict)
            )
        except (ValueError, OverflowError):
            return False
        if len(aircraft) != len(records) or len({point.icao for point in aircraft}) != len(aircraft):
            return False
        if self._publisher is not None and publisher != self._publisher:
            self._retired.add(self._publisher)
        self._publisher = publisher
        self._sequence = sequence
        self._last_received = self._clock() if running else None
        self._publish(aircraft if running else ())
        return True

    def expire(self) -> bool:
        """!
        @brief Clear aircraft when telemetry becomes stale.
        @param self Current instance.
        @return Whether stale state was cleared.
        """
        if self._last_received is None:
            return False
        if self._clock() - self._last_received < self._timeout:
            return False
        self._last_received = None
        self._publish(())
        return True

    def disconnect(self) -> None:
        """!
        @brief Clear visible aircraft without accepting old sequence numbers.
        @param self Current instance.
        """
        self._last_received = None
        self._publish(())
