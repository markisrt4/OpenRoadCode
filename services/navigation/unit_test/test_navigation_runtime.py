# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Tests for navigation runtime ownership and telemetry publication."""

from __future__ import annotations

import math
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from navigationforge.route_planning import (
    GeoPoint,
    RouteManeuver,
    RouteRequest,
    RouteResult,
)

from messaging.contracts.route_guidance import ROUTE_GUIDANCE_STATE_TOPIC
from services.navigation.navigation_runtime import NavigationRuntime


def test_host_location_permission_is_prepared_by_the_navigation_owner():
    source, controller = Mock(), Mock()
    source.url = "http://localhost:8765/"
    runtime = NavigationRuntime(controller, Mock(), source="test", host_location_source=source)
    response = runtime._command_server._handle_request(
        {"command": "navigation.location.host.prepare"}
    )
    assert response["ok"] is True
    assert response["data"]["url"] == "http://localhost:8765/"
    source.start.assert_called_once_with(controller.update_host_position_state)
    runtime.close()
    source.stop.assert_called_once_with()


def _route() -> RouteResult:
    return RouteResult(
        1.0,
        120.0,
        (GeoPoint.from_degrees(42.0, -83.0), GeoPoint.from_degrees(42.0, -82.99)),
        (RouteManeuver("Continue", None, 1.0, 120.0, 0, 1),),
    )


def test_runtime_rejects_nonpositive_rate():
    with pytest.raises(ValueError):
        NavigationRuntime(Mock(), Mock(), source="test", rate_hz=0.0)


def test_runtime_uses_supplied_controller_for_command_service():
    controller = Mock()
    publisher = Mock()
    runtime = NavigationRuntime(
        controller,
        publisher,
        source="test-navigation",
        command_endpoint="inproc://navigation-runtime-unit-test",
    )
    try:
        assert runtime._command_server._service._controller is controller
    finally:
        runtime.close()


def test_route_start_creates_active_session_from_planned_route():
    route = _route()
    route_planner = Mock()
    route_planner.calculate_route.return_value = route
    runtime = NavigationRuntime(
        Mock(),
        Mock(),
        source="test-navigation",
        command_endpoint="inproc://navigation-runtime-route-start-test",
        route_planning_controller=route_planner,
    )
    request = RouteRequest(
        GeoPoint.from_degrees(42.0, -83.0),
        GeoPoint.from_degrees(42.1, -82.9),
    )

    try:
        runtime._activate_route(request, route)

        assert runtime._guidance_controller is not None
        assert runtime._session_controller is not None
        assert runtime._session_controller.state is not None
        assert runtime._session_controller.state.route is route
        assert runtime._session_controller.state.destination == request.destination
    finally:
        runtime.close()


def test_valid_position_fix_advances_guidance_and_session():
    route = _route()
    route_planner = Mock()
    route_planner.calculate_route.return_value = route
    publisher = Mock()
    runtime = NavigationRuntime(
        Mock(),
        publisher,
        source="test-navigation",
        command_endpoint="inproc://navigation-runtime-guidance-test",
        route_planning_controller=route_planner,
    )
    request = RouteRequest(
        GeoPoint.from_degrees(42.0, -83.0),
        GeoPoint.from_degrees(42.1, -82.9),
    )

    try:
        runtime._activate_route(request, route)
        session = runtime._session_controller
        assert session is not None
        session.update = Mock(wraps=session.update)
        state = SimpleNamespace(
            position=SimpleNamespace(
                has_fix=True,
                latitude_rad=math.radians(42.0),
                longitude_rad=math.radians(-82.995),
            )
        )

        runtime._update_guidance(state)

        session.update.assert_called_once()
        position, guidance = session.update.call_args.args
        assert position == GeoPoint.from_degrees(42.0, -82.995)
        assert guidance.distance_along_route_m > 0.0
        publisher.publish.assert_called_once()
        topic, payload = publisher.publish.call_args.args
        assert topic == ROUTE_GUIDANCE_STATE_TOPIC
        assert payload["version"] == 1
        assert payload["source"] == "test-navigation-guidance"
        assert payload["data"]["instruction"] == "Continue"
        assert payload["data"]["distance_to_maneuver_m"] is not None
        assert payload["data"]["distance_remaining_m"] > 0.0
    finally:
        runtime.close()


def test_cached_position_does_not_advance_guidance():
    route = _route()
    publisher = Mock()
    runtime = NavigationRuntime(
        Mock(),
        publisher,
        source="test-navigation",
        command_endpoint="inproc://navigation-runtime-cached-guidance-test",
        route_planning_controller=Mock(),
    )
    request = RouteRequest(GeoPoint.from_degrees(42.0, -83.0), GeoPoint.from_degrees(42.1, -82.9))

    try:
        runtime._activate_route(request, route)
        session = runtime._session_controller
        assert session is not None
        session.update = Mock(wraps=session.update)

        runtime._update_guidance(
            SimpleNamespace(
                position=SimpleNamespace(
                    has_fix=True,
                    is_cached=True,
                    latitude_rad=math.radians(42.0),
                    longitude_rad=math.radians(-82.995),
                )
            )
        )

        session.update.assert_not_called()
        publisher.publish.assert_not_called()
    finally:
        runtime.close()


def test_cancel_clears_active_session_state():
    route = _route()
    route_planner = Mock()
    runtime = NavigationRuntime(
        Mock(),
        Mock(),
        source="test-navigation",
        command_endpoint="inproc://navigation-runtime-cancel-test",
        route_planning_controller=route_planner,
    )
    request = RouteRequest(GeoPoint.from_degrees(42.0, -83.0), GeoPoint.from_degrees(42.1, -82.9))

    try:
        runtime._activate_route(request, route)
        runtime._cancel_route()

        assert runtime._session_controller is not None
        assert runtime._session_controller.state is None
    finally:
        runtime.close()


@pytest.mark.parametrize("transition", ["cancel", "arrival", "replacement", "close"])
def test_route_lifecycle_stops_playback(transition):
    route = _route()
    simulator = Mock()
    runtime = NavigationRuntime(
        Mock(),
        Mock(),
        source="test-navigation",
        command_endpoint="inproc://navigation-runtime-playback-lifecycle",
        route_planning_controller=Mock(),
        route_simulator=simulator,
    )
    request = RouteRequest(route.shape[0], route.shape[-1])
    try:
        runtime._activate_route(request, route)
        runtime._start_route_simulation(30.0)
        simulator.follow_route.assert_called_once_with(route.geometry(), time_scale=30.0)
        simulator.stop_route.reset_mock()
        if transition == "cancel":
            runtime._cancel_route()
        elif transition == "arrival":
            runtime._update_guidance(
                SimpleNamespace(
                    position=SimpleNamespace(
                        has_fix=True,
                        latitude_rad=math.radians(42.0),
                        longitude_rad=math.radians(-82.99),
                    )
                )
            )
        elif transition == "replacement":
            runtime._activate_route(request, route)
        else:
            runtime.close()
        simulator.stop_route.assert_called_once()
    finally:
        runtime.close()
