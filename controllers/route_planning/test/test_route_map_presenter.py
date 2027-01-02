# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from unittest.mock import Mock

from navigationforge.route_planning import (
    GeoPoint,
    RouteResult,
)

from controllers.route_planning.route_map_presenter import (
    present_route,
)


def test_present_route() -> None:
    route = RouteResult(
        distance_m=16093.4400,
        duration_s=600.0,
        shape=(
            GeoPoint.from_degrees(
                latitude_deg=42.3500,
                longitude_deg=-83.1000,
            ),
            GeoPoint.from_degrees(
                latitude_deg=42.3314,
                longitude_deg=-83.0458,
            ),
        ),
        maneuvers=(),
    )

    map_renderer = Mock()

    present_route(
        route=route,
        map_renderer=map_renderer,
        padding=50.0,
    )

    map_renderer.set_route.assert_called_once()

    map_renderer.fit_bounds.assert_called_once_with(
        south=42.3314,
        west=-83.1000,
        north=42.3500,
        east=-83.0458,
        padding=50.0,
    )
