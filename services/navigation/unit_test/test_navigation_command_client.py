# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from __future__ import annotations

import threading
import time

from navigationforge.geospatial import AltitudeReference
from navigationforge.route_planning import GeoPoint, RouteRequest, RouteTurn

from services.navigation.navigation_command_client import NavigationCommandClient
from services.navigation.navigation_command_service import (
    NavigationCommandService,
)
from services.navigation.zeromq_navigation_command_server import ZeroMqNavigationCommandServer


class _NavigationController:
    pass


class _RoutePlanner:
    def calculate_route(self, request):
        from navigationforge.route_planning import RouteManeuver, RouteResult

        return RouteResult(
            distance_m=20116.8000,
            duration_s=900.0,
            shape=(request.origin, request.destination),
            maneuvers=(
                RouteManeuver(
                    instruction="Continue to destination",
                    verbal_instruction=None,
                    distance_m=20116.8000,
                    duration_s=900.0,
                    begin_shape_index=0,
                    end_shape_index=1,
                    turn=RouteTurn.LEFT,
                    road_name="Main Street",
                ),
            ),
        )


def test_calculate_route_round_trip() -> None:
    endpoint = "tcp://127.0.0.1:15661"
    service = NavigationCommandService(
        _NavigationController(),
        route_planning_controller=_RoutePlanner(),
    )
    server = ZeroMqNavigationCommandServer(service, endpoint)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 2.0
    while not server.is_running:
        if time.monotonic() >= deadline:
            raise RuntimeError("server did not start")
        time.sleep(0.01)

    try:
        client = NavigationCommandClient(endpoint, timeout_ms=1000)
        request = RouteRequest(
            origin=GeoPoint.from_degrees(42.8028, -83.0127),
            destination=GeoPoint.from_degrees(42.3314, -83.0458, 220, AltitudeReference.ELLIPSOID),
        )
        route = client.calculate_route(request)
        assert route.distance_m == 20116.8000
        assert route.duration_s == 900.0
        assert route.shape == (request.origin, request.destination)
        assert route.maneuvers[0].instruction == "Continue to destination"
        assert route.maneuvers[0].turn is RouteTurn.LEFT
        assert route.maneuvers[0].road_name == "Main Street"
    finally:
        server.close()
        thread.join(timeout=1.0)


def test_legacy_route_response_converts_miles_and_degrees() -> None:
    route = NavigationCommandClient._decode_route(
        {
            "distance_miles": 2.0,
            "duration_seconds": 60.0,
            "shape": [{"latitude": 0.5, "longitude": -1.0}],
            "maneuvers": [],
        }
    )
    assert route.distance_m == 3218.688
    assert route.duration_s == 60.0
    assert route.shape == (GeoPoint.from_degrees(0.5, -1.0),)
