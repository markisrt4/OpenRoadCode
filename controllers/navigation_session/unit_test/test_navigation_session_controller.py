# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from unittest.mock import Mock

from navigationforge.route_guidance import RouteGuidanceController, RouteGuidanceState
from navigationforge.route_planning import (
    GeoPoint,
    RouteManeuver,
    RouteRequest,
    RouteResult,
    TravelMode,
)

from controllers.navigation_session import NavigationSessionController
from controllers.route_guidance import ReroutePolicy


def _route(offset: float = 0.0) -> RouteResult:
    return RouteResult(
        1609.344,
        120.0,
        (
            GeoPoint.from_degrees(42.0 + offset, -83.0),
            GeoPoint.from_degrees(42.0 + offset, -82.99),
        ),
        (RouteManeuver("Continue", None, 1609.344, 120.0, 0, 1),),
    )


def _guidance(*, off_route: bool, complete: bool = False) -> RouteGuidanceState:
    return RouteGuidanceState(
        distance_along_route_m=321.8688,
        distance_remaining_m=1287.4752,
        distance_from_route_m=160.9344 if off_route else 0.0,
        current_maneuver_index=0,
        current_maneuver=None,
        distance_to_maneuver_m=1287.4752,
        off_route=off_route,
        route_complete=complete,
    )


def test_start_owns_destination_mode_and_route() -> None:
    initial = _route()
    guidance = RouteGuidanceController(initial)
    session = NavigationSessionController(
        Mock(calculate_route=Mock(return_value=initial)),
        guidance,
        ReroutePolicy(off_route_delay_s=0.0),
    )
    request = RouteRequest(
        GeoPoint.from_degrees(42.0, -83.0),
        GeoPoint.from_degrees(42.1, -82.9),
        TravelMode.AUTO,
    )

    session.start(request, route=initial)

    assert session.state is not None
    assert session.state.destination == request.destination
    assert session.state.travel_mode is TravelMode.AUTO
    assert session.state.route is initial


def test_sustained_off_route_calculates_from_current_position() -> None:
    clock = [0.0]
    initial = _route()
    replacement = _route(0.01)
    requests = []

    def calculate(request: RouteRequest) -> RouteResult:
        requests.append(request)
        return replacement

    guidance = RouteGuidanceController(initial)
    session = NavigationSessionController(
        Mock(calculate_route=calculate),
        guidance,
        ReroutePolicy(off_route_delay_s=3.0, clock=lambda: clock[0]),
    )
    destination = GeoPoint.from_degrees(42.1, -82.9)
    session.start(
        RouteRequest(GeoPoint.from_degrees(42.0, -83.0), destination, TravelMode.AUTO),
        route=initial,
    )
    current = GeoPoint.from_degrees(42.02, -82.98)

    assert session.update(current, _guidance(off_route=True)) is None
    clock[0] = 3.1
    result = session.update(current, _guidance(off_route=True))

    assert result is replacement
    assert requests == [RouteRequest(current, destination, TravelMode.AUTO)]
    assert session.state is not None
    assert session.state.route is replacement


def test_route_changed_callback_receives_replacement() -> None:
    initial = _route()
    replacement = _route(0.01)
    changed: list[RouteResult] = []
    guidance = RouteGuidanceController(initial)
    session = NavigationSessionController(
        Mock(calculate_route=Mock(return_value=replacement)),
        guidance,
        ReroutePolicy(off_route_delay_s=0.0),
        on_route_changed=changed.append,
    )
    session.start(
        RouteRequest(GeoPoint.from_degrees(42.0, -83.0), GeoPoint.from_degrees(42.1, -82.9)),
        route=initial,
    )
    changed.clear()

    session.update(GeoPoint.from_degrees(42.02, -82.98), _guidance(off_route=True))

    assert changed == [replacement]


def test_cancel_prevents_reroute() -> None:
    initial = _route()
    calls: list[RouteRequest] = []

    def plan(request: RouteRequest) -> RouteResult:
        calls.append(request)
        return _route(0.01)

    guidance = RouteGuidanceController(initial)
    session = NavigationSessionController(
        Mock(calculate_route=plan),
        guidance,
        ReroutePolicy(off_route_delay_s=0.0),
    )
    session.start(
        RouteRequest(GeoPoint.from_degrees(42.0, -83.0), GeoPoint.from_degrees(42.1, -82.9)),
        route=initial,
    )
    session.cancel()

    assert session.update(GeoPoint.from_degrees(42.02, -82.98), _guidance(off_route=True)) is None
    assert calls == []
