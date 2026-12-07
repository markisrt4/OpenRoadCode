# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from navigationforge.route_planning import (
    GeoPoint,
    RouteResult,
)

from controllers.route_planning.route_geojson_mapper import (
    route_to_geojson,
)


def test_route_to_geojson() -> None:
    route = RouteResult(
        distance_m=20116.8000,
        duration_s=900.0,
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

    result = route_to_geojson(route)

    assert result == {
        "type": "Feature",
        "properties": {
            "distance_m": 20116.8000,
            "duration_s": 900.0,
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-83.1000, 42.3500],
                [-83.0458, 42.3314],
            ],
        },
    }
