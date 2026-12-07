# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Adapt ORC route results to the shared playback implementation."""

from navigationforge.route_geometry import RouteGeometry
from navigationforge.route_playback_position_source import RoutePlaybackPositionSource as SharedSource

from controllers.navigation.route_geometry_adapter import route_geometry
from controllers.route_planning.route_planning_types import RouteResult


class RoutePlaybackPositionSource(SharedSource):
    """Retain the application route contract without duplicating source logic."""

    def follow_route(self, route: RouteResult | RouteGeometry, *, time_scale: float = 60.0) -> None:
        """Convert application routes and delegate playback to the library."""
        geometry = route if isinstance(route, RouteGeometry) else route_geometry(route)
        super().follow_route(geometry, time_scale=time_scale)
