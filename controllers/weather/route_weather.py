# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Arrival-time forecasts sampled along an active route."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import requests
from navigationforge.geospatial import distance_m
from navigationforge.route_geometry import RouteGeometry
from navigationforge.route_planning import GeoPoint, RouteResult
from navigationforge.route_timing import RouteTiming

from controllers.weather.providers.open_meteo_weather_provider import OpenMeteoWeatherProvider


@dataclass(frozen=True)
class RouteCheckpoint:
    point: GeoPoint
    arrival: datetime
    distance_m: float


@dataclass(frozen=True)
class RouteWeather:
    checkpoint: RouteCheckpoint
    temperature_c: float | None
    rain_probability: float | None
    wind_kmh: float | None
    condition: str


def sample_route(
    route: RouteResult, departure: datetime, progress: float = 0
) -> tuple[RouteCheckpoint, ...]:
    """Sample up to six remaining checkpoints using maneuver travel times.

    Progress is a fraction of total route distance. Arrival times are estimates
    from the calculated route, without live traffic or planned stops.
    """
    if not route.shape or not math.isfinite(route.duration_s) or route.duration_s < 0:
        raise ValueError("Route has no usable geometry or travel time")
    if all(distance_m(route.shape[0], point) == 0 for point in route.shape[1:]):
        return (RouteCheckpoint(route.shape[-1], departure, 0),)
    geometry = RouteGeometry(route.shape, route.duration_s)
    timing = RouteTiming(geometry, route.maneuvers)
    total = geometry.length_m
    progress = max(0, min(1, progress))
    start_distance = total * progress
    start_time = timing.elapsed_s(start_distance)
    count = min(6, max(2, math.ceil((total - start_distance) / 50000) + 1))
    result = []
    for index in range(count):
        distance = start_distance + (total - start_distance) * index / (count - 1)
        point, _ = geometry.position_at(distance)
        seconds = timing.elapsed_s(distance)
        result.append(
            RouteCheckpoint(
                point,
                departure + timedelta(seconds=seconds - start_time),
                distance - start_distance,
            )
        )
    return tuple(result)


class RouteWeatherProvider:
    """Fetch a single batch of hourly forecasts in UTC for route checkpoints."""

    def __init__(self, session: requests.Session | None = None) -> None:
        self._session = session or requests.Session()

    def close(self) -> None:
        """Release pooled forecast connections."""
        self._session.close()

    def forecast(self, checkpoints: tuple[RouteCheckpoint, ...]) -> tuple[RouteWeather, ...]:
        if not checkpoints:
            return ()
        params: dict[str, str | int] = {
            "latitude": ",".join(str(math.degrees(c.point.latitude_rad)) for c in checkpoints),
            "longitude": ",".join(str(math.degrees(c.point.longitude_rad)) for c in checkpoints),
            "hourly": "temperature_2m,precipitation_probability,wind_speed_10m,weather_code",
            "timezone": "UTC",
            "timeformat": "unixtime",
            "forecast_days": 7,
            "temperature_unit": "celsius",
            "wind_speed_unit": "kmh",
        }
        response = self._session.get(
            OpenMeteoWeatherProvider.URL,
            params=params,
            timeout=15,
        )
        response.raise_for_status()
        payload = response.json()
        locations = payload if isinstance(payload, list) else [payload]
        if len(locations) != len(checkpoints):
            raise ValueError("Route forecast returned an unexpected number of locations")
        results = []
        for checkpoint, location in zip(checkpoints, locations, strict=True):
            hourly = location.get("hourly", {})
            times = hourly.get("time", [])
            if not times:
                raise ValueError("Route forecast has no hourly data")
            arrival = checkpoint.arrival.astimezone(timezone.utc).timestamp()
            index = min(range(len(times)), key=lambda i: abs(times[i] - arrival))
            if abs(times[index] - arrival) > 3600:
                raise ValueError("Route arrival is outside the available hourly forecast")

            def value(
                key: str,
                low: float,
                high: float,
                hourly: Mapping[str, Sequence[object]] = hourly,
                index: int = index,
            ) -> float | None:
                values = hourly.get(key, [])
                item = values[index] if index < len(values) else None
                return (
                    item
                    if isinstance(item, (float, int))
                    and math.isfinite(item)
                    and low <= item <= high
                    else None
                )

            code = value("weather_code", 0, 99)
            results.append(
                RouteWeather(
                    checkpoint,
                    value("temperature_2m", -100, 70),
                    value("precipitation_probability", 0, 100),
                    value("wind_speed_10m", 0, 500),
                    OpenMeteoWeatherProvider._condition(code).value.replace("_", " "),
                )
            )
        return tuple(results)
