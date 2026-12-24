# SPDX-License-Identifier: MIT
"""Native map presentation adapter for aircraft overlay snapshots."""

from collections import deque
from math import degrees, isfinite
from typing import Protocol

from ui.adsb.aircraft_overlay_state import AircraftOverlayState
from ui.adsb.aircraft_overlay_ui_if import AircraftOverlayUiIf


class AircraftRendererIf(Protocol):
    """Native aircraft feature publication contract."""

    def set_aircraft(self, geojson: dict[str, object]) -> None: ...


class MapAircraftOverlayUi(AircraftOverlayUiIf):
    def __init__(self, renderer: AircraftRendererIf) -> None:
        self._renderer = renderer
        self._trail: deque[list[float]] = deque(maxlen=120)
        self._trail_icao: str | None = None

    def set_aircraft_overlay_state(self, state: AircraftOverlayState) -> None:
        features: list[dict[str, object]] = []
        if self._trail_icao != state.selected_icao or not state.enabled:
            self._trail.clear()
            self._trail_icao = state.selected_icao
        if state.enabled:
            for aircraft in state.aircraft:
                point = aircraft.position
                if point is None:
                    continue
                latitude = degrees(point.latitude_rad)
                longitude = degrees(point.longitude_rad)
                if not (
                    isfinite(latitude)
                    and isfinite(longitude)
                    and -90 <= latitude <= 90
                    and -180 <= longitude <= 180
                ):
                    continue
                if aircraft.icao.upper() == state.selected_icao and not aircraft.stale:
                    coordinate = [longitude, latitude]
                    if not self._trail or self._trail[-1] != coordinate:
                        self._trail.append(coordinate)
                props: dict[str, object] = {
                    "icao": aircraft.icao.upper(),
                    "selected": aircraft.icao.upper() == state.selected_icao,
                    "aircraft_kind": "rotor"
                    if aircraft.emitter_type_code == 4 and aircraft.emitter_category == 7
                    else "light"
                    if aircraft.emitter_type_code == 4 and aircraft.emitter_category in (1, 2)
                    else "jet",
                }
                if aircraft.callsign:
                    props["callsign"] = aircraft.callsign
                if aircraft.heading_rad is not None and isfinite(aircraft.heading_rad):
                    props["heading_deg"] = degrees(aircraft.heading_rad) % 360
                altitude = aircraft.altitude_m
                if altitude is None:
                    altitude = point.altitude_m
                if altitude is not None and isfinite(altitude):
                    props["altitude_ft"] = altitude / 0.3048
                if aircraft.speed_m_s is not None and isfinite(aircraft.speed_m_s):
                    props["speed_kt"] = aircraft.speed_m_s / (1852 / 3600)
                if aircraft.vertical_speed_m_s is not None and isfinite(
                    aircraft.vertical_speed_m_s
                ):
                    props["vertical_rate_fpm"] = aircraft.vertical_speed_m_s * 60 / 0.3048
                if aircraft.last_seen is not None and isfinite(aircraft.last_seen):
                    props["last_seen"] = aircraft.last_seen
                features.append(
                    {
                        "type": "Feature",
                        "id": aircraft.icao.upper(),
                        "geometry": {"type": "Point", "coordinates": [longitude, latitude]},
                        "properties": props,
                    }
                )
        if state.trail_visible and len(self._trail) >= 2:
            features.insert(
                0,
                {
                    "type": "Feature",
                    "id": "selected-aircraft-trail",
                    "geometry": {"type": "LineString", "coordinates": list(self._trail)},
                    "properties": {},
                },
            )
        self._renderer.set_aircraft({"type": "FeatureCollection", "features": features})
