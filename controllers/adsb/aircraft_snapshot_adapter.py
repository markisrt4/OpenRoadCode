# SPDX-License-Identifier: MIT
"""Convert SDRForge tracker records to the immutable SI UI contract."""

from collections.abc import Iterable, Mapping
from dataclasses import asdict, is_dataclass
from math import radians

from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.navigation.map_ui_if import GeoPoint


def _number(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _string(value: object) -> str | None:
    return value if isinstance(value, str) else None


def aircraft_from_snapshot(
    snapshot: Iterable[object],
) -> tuple[AircraftPoint, ...]:
    """Accept mappings or SDRForge aircraft dataclass instances."""
    result: list[AircraftPoint] = []

    for raw in snapshot:
        item: Mapping[str, object]

        if is_dataclass(raw) and not isinstance(raw, type):
            item = asdict(raw)
        elif isinstance(raw, Mapping):
            item = raw
        else:
            raise TypeError("Expected an aircraft mapping or dataclass")

        icao = _string(item.get("icao"))
        if icao is None:
            raise ValueError("Aircraft snapshot requires an ICAO identifier")

        lat = _number(item.get("latitude"))
        lon = _number(item.get("longitude"))
        altitude = _number(item.get("altitude_ft"))
        speed = _number(item.get("speed_kt"))
        heading = _number(item.get("heading_deg"))
        vertical_rate = _number(item.get("vertical_rate_fpm"))

        position = None
        if lat is not None and lon is not None:
            position = GeoPoint(
                radians(lat),
                radians(lon),
                altitude * 0.3048 if altitude is not None else None,
            )

        result.append(
            AircraftPoint(
                icao=icao,
                position=position,
                callsign=_string(item.get("callsign")),
                speed_m_s=speed * 1852 / 3600 if speed is not None else None,
                heading_rad=radians(heading) if heading is not None else None,
                vertical_speed_m_s=vertical_rate * 0.3048 / 60
                if vertical_rate is not None
                else None,
                last_seen=_number(item.get("last_seen")),
                simulated=item.get("simulated") is True,
                stale=item.get("stale") is True,
            )
        )

    return tuple(result)
