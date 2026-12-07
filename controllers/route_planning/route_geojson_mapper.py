# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Convert route-planning types to GeoJSON."""

from __future__ import annotations

from math import degrees
from typing import Any

from navigationforge.route_planning import (
    RouteResult,
)


def route_to_geojson(
    route: RouteResult,
) -> dict[str, Any]:
    """Convert a calculated route to a GeoJSON feature.

    @param route Route whose decoded shape should become a LineString.
    @return GeoJSON Feature containing the route geometry and summary.
    """

    coordinates = [
        [
            degrees(point.longitude_rad),
            degrees(point.latitude_rad),
        ]
        for point in route.shape
    ]

    return {
        "type": "Feature",
        "properties": {
            "distance_m": route.distance_m,
            "duration_s": route.duration_s,
        },
        "geometry": {
            "type": "LineString",
            "coordinates": coordinates,
        },
    }
