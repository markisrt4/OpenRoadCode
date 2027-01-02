# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

import pytest
from navigationforge.route_geojson import (
    route_to_geojson,
)
from navigationforge.route_planning import (
    GeoPoint,
    RouteResult,
)


def test_route_to_geojson() -> None:
    route = RouteResult(
        distance_m=20116.8,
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
            "distance_m": 20116.8,
            "duration_s": 900.0,
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                pytest.approx([-83.1000, 42.3500]),
                pytest.approx([-83.0458, 42.3314]),
            ],
        },
    }
