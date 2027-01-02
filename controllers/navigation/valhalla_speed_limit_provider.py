# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Read mapped legal limits, never inferred routing speeds, from Valhalla."""

from navigationforge.geospatial import GeoPoint as NavigationPoint
from navigationforge.valhalla_speed_limit import ValhallaSpeedLimitProvider as SpeedLimitLookup

from protocols.valhalla.valhalla_http_client import ValhallaHttpClient
from ui.navigation.map_ui_if import GeoPoint
from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitState


class ValhallaSpeedLimitProvider:
    """Present the shared trace match as ORC road-limit state."""

    def __init__(self, client: ValhallaHttpClient) -> None:
        self._provider = SpeedLimitLookup(client)

    def lookup(self, trace: tuple[GeoPoint, ...]) -> RoadSpeedLimitState:
        limit = self._provider.lookup(
            tuple(NavigationPoint(point.latitude_rad, point.longitude_rad) for point in trace)
        )
        if limit is None:
            return RoadSpeedLimitState()
        return RoadSpeedLimitState(limit.speed_mps, limit.road_name)
