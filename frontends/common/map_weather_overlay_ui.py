# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Native map adapter for toolkit-independent weather overlay snapshots."""

import math
from collections.abc import Callable
from typing import Protocol

from common.units.unit_system import UnitSystem
from ui.weather.weather_overlay_state import (
    CityWeatherOverlayState,
    ModelWeatherOverlayState,
    RouteWeatherOverlayState,
)
from ui.weather.weather_overlay_ui_if import WeatherOverlayUiIf

from .weather_overlay_format import route_weather_label, weather_value


class _WeatherRenderer(Protocol):
    def set_city_weather(self, geojson: dict[str, object]) -> None: ...

    def set_route_weather(self, geojson: dict[str, object]) -> None: ...

    def set_weather_field(
        self,
        tile_url: str | None,
        *,
        enabled: bool = True,
        frame_time: int | None = None,
        opacity: float = 0.45,
        max_zoom: int = 22,
    ) -> None: ...


class MapWeatherOverlayUi(WeatherOverlayUiIf):
    """Translate SI weather state into renderer-specific GeoJSON and raster commands."""

    def __init__(self, renderer: _WeatherRenderer, unit_system: Callable[[], UnitSystem]) -> None:
        self._renderer, self._unit_system = renderer, unit_system

    def set_city_weather_state(self, state: CityWeatherOverlayState) -> None:
        features = []
        if state.enabled and state.visible:
            for point in state.points:
                features.append(
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "Point",
                            "coordinates": [
                                math.degrees(point.position.longitude_rad),
                                math.degrees(point.position.latitude_rad),
                            ],
                        },
                        "properties": {
                            "name": point.name,
                            "weather_city_id": point.city_id,
                            "value": weather_value(
                                point.value_si, state.kind, self._unit_system().value == "imperial"
                            ),
                            "color": "#f8e58b"
                            if state.kind == "temperature"
                            else "#a6edff"
                            if state.kind == "wind"
                            else "#a2f2c4",
                        },
                    }
                )
        self._renderer.set_city_weather({"type": "FeatureCollection", "features": features})

    def set_model_weather_state(self, state: ModelWeatherOverlayState) -> None:
        raster = state.raster
        if raster is None:
            self._renderer.set_weather_field(None, enabled=False)
        else:
            self._renderer.set_weather_field(
                raster.tile_url,
                frame_time=raster.frame_time,
                max_zoom=raster.max_zoom,
                opacity=raster.opacity,
            )

    def set_route_weather_state(self, state: RouteWeatherOverlayState) -> None:
        features = []
        if state.enabled and state.layers:
            for index, point in enumerate(state.points, 1):
                arrival = point.arrival.astimezone().strftime("%I:%M %p").lstrip("0")
                features.append(
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "Point",
                            "coordinates": [
                                math.degrees(point.position.longitude_rad),
                                math.degrees(point.position.latitude_rad),
                            ],
                        },
                        "properties": {
                            "label": f"{index} · ~{arrival}\n"
                            + route_weather_label(
                                point, state.layers, self._unit_system().value == "imperial"
                            )
                        },
                    }
                )
        self._renderer.set_route_weather({"type": "FeatureCollection", "features": features})
