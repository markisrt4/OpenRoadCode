# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

import math
from unittest.mock import Mock, patch

from navigationforge.route_planning import (
    GeoPoint as RouteGeoPoint,
)
from navigationforge.route_planning import (
    RouteResult,
)

from controllers.navigation.navigation_route_request_handler import (
    NavigationRouteRequestHandler,
)
from services.navigation.navigation_command_client import NavigationCommandClient
from ui.navigation import (
    GeoPoint,
    RouteAlternativeRequestHandlerIf,
    RouteRecalculationRequestHandlerIf,
    RouteRequestHandlerIf,
    RouteSimulationRequestHandlerIf,
    RouteTravelModeRequestHandlerIf,
    RouteVoiceGuidanceRequestHandlerIf,
    RouteWaypointRequestHandlerIf,
)
from ui.navigation.route_types import TravelMode


def test_start_route_converts_ui_point_and_presents_route() -> None:
    client = Mock()
    renderer = Mock()
    route = RouteResult(
        distance_m=1609.3440,
        duration_s=60.0,
        shape=(RouteGeoPoint.from_degrees(42.8, -83.0), RouteGeoPoint.from_degrees(42.7, -83.1)),
        maneuvers=(),
    )
    client.start_route.return_value = route
    handler = NavigationRouteRequestHandler(client, renderer)

    destination = GeoPoint(math.radians(42.7), math.radians(-83.1))
    with patch("controllers.navigation.navigation_route_request_handler.present_route") as present:
        handler.request_start_route(destination, TravelMode.AUTO)

    args, kwargs = client.start_route.call_args
    assert math.isclose(args[0].latitude_rad, math.radians(42.7))
    assert math.isclose(args[0].longitude_rad, math.radians(-83.1))
    assert kwargs["travel_mode"].name == "AUTO"
    present.assert_called_once_with(route, renderer)


def test_cancel_route_clears_renderer_route() -> None:
    client = Mock()
    renderer = Mock()
    handler = NavigationRouteRequestHandler(client, renderer)

    handler.request_cancel_route()

    client.cancel_route.assert_called_once_with()
    renderer.set_route.assert_called_once_with({"type": "FeatureCollection", "features": []})


def test_close_closes_renderer_client() -> None:
    renderer = Mock()
    handler = NavigationRouteRequestHandler(Mock(), renderer)

    handler.close()

    renderer.close.assert_called_once_with()


def test_route_simulation_requests_delegate_to_navigation_client() -> None:
    client = Mock()
    renderer = Mock()
    handler = NavigationRouteRequestHandler(client, renderer)

    handler.request_start_route_simulation(time_scale=30.0)
    handler.request_stop_route_simulation()

    client.simulate_active_route.assert_called_once_with(time_scale=30.0)
    client.stop_route_simulation.assert_called_once_with()


def test_route_observers_follow_successful_start_and_cancel() -> None:
    client, renderer, observer = Mock(), Mock(), Mock()
    route = RouteResult(
        1, 60, (RouteGeoPoint.from_degrees(42, -83), RouteGeoPoint.from_degrees(43, -83)), ()
    )
    client.start_route.return_value = route
    handler = NavigationRouteRequestHandler(client, renderer)
    handler.observe_route(observer)
    assert handler.active_route is None
    handler.request_start_route(GeoPoint(math.radians(43), math.radians(-83)), TravelMode.AUTO)
    assert handler.active_route == route
    observer.assert_called_once_with(route)
    handler.request_cancel_route()
    assert handler.active_route is None
    assert observer.call_args.args == (None,)


def test_service_adapter_advertises_only_supported_capabilities() -> None:
    handler = NavigationRouteRequestHandler(Mock(spec=NavigationCommandClient), Mock())
    assert isinstance(handler, RouteRequestHandlerIf)
    assert isinstance(handler, RouteSimulationRequestHandlerIf)
    for capability in (
        RouteWaypointRequestHandlerIf,
        RouteAlternativeRequestHandlerIf,
        RouteRecalculationRequestHandlerIf,
        RouteTravelModeRequestHandlerIf,
        RouteVoiceGuidanceRequestHandlerIf,
    ):
        assert not isinstance(handler, capability)
        for method in capability.__abstractmethods__:
            assert not hasattr(handler, method)


def test_start_route_forwards_selected_costing_mode_without_local_settings() -> None:
    client, renderer = Mock(spec=NavigationCommandClient), Mock()
    handler = NavigationRouteRequestHandler(client, renderer)
    destination = GeoPoint(math.radians(42), math.radians(-83))
    with patch("controllers.navigation.navigation_route_request_handler.present_route"):
        for mode in handler.supported_travel_modes:
            handler.request_start_route(destination, mode)
            assert client.start_route.call_args.kwargs["travel_mode"].name == mode.name


def test_unsupported_transit_is_discoverable_and_rejected_before_service_call() -> None:
    import pytest

    client, renderer = Mock(spec=NavigationCommandClient), Mock()
    handler = NavigationRouteRequestHandler(client, renderer)
    assert handler.supported_travel_modes == frozenset(
        (
            TravelMode.AUTO,
            TravelMode.BICYCLE,
            TravelMode.PEDESTRIAN,
        )
    )
    with pytest.raises(ValueError, match="Unsupported route travel mode: TRANSIT"):
        handler.request_start_route(GeoPoint(0, 0), TravelMode.TRANSIT)
    client.start_route.assert_not_called()
    renderer.set_route.assert_not_called()


def test_failed_route_start_preserves_active_route_and_does_not_notify() -> None:
    client, renderer, observer = Mock(spec=NavigationCommandClient), Mock(), Mock()
    handler = NavigationRouteRequestHandler(client, renderer)
    route = RouteResult(
        1, 60, (RouteGeoPoint.from_degrees(42, -83), RouteGeoPoint.from_degrees(43, -83)), ()
    )
    client.start_route.return_value = route
    destination = GeoPoint(math.radians(43), math.radians(-83))
    handler.observe_route(observer)
    with patch("controllers.navigation.navigation_route_request_handler.present_route"):
        handler.request_start_route(destination, TravelMode.AUTO)
    observer.reset_mock()
    client.start_route.side_effect = RuntimeError("service unavailable")
    import pytest

    with pytest.raises(RuntimeError, match="service unavailable"):
        handler.request_start_route(destination, TravelMode.AUTO)
    assert handler.active_route is route
    observer.assert_not_called()
