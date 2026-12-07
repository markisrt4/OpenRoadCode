# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Command service for navigation, routing, and active-route lifecycle."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Mapping

from controllers.navigation.geocoding import GeocoderIf
from controllers.navigation.navigation_controller_if import NavigationControllerIf
from controllers.route_planning.route_planning_controller_if import RoutePlanningControllerIf
from controllers.route_planning.route_planning_types import (
    GeoPoint,
    RouteRequest,
    RouteResult,
    TravelMode,
)

CALIBRATE_STATIONARY_COMMAND = "navigation.calibrate_stationary"
RESET_HEADING_COMMAND = "navigation.reset_heading"
CALCULATE_ROUTE_COMMAND = "navigation.route.calculate"
START_ROUTE_COMMAND = "navigation.route.start"
CANCEL_ROUTE_COMMAND = "navigation.route.cancel"
SIMULATE_ROUTE_COMMAND = "navigation.route.simulate"
STOP_ROUTE_SIMULATION_COMMAND = "navigation.route.simulation.stop"
PREPARE_HOST_LOCATION_COMMAND = "navigation.location.host.prepare"

RouteStartedCallback = Callable[[RouteRequest, RouteResult], None]
RouteCancelledCallback = Callable[[], None]
RouteSimulationStartedCallback = Callable[[float], None]
RouteSimulationStoppedCallback = Callable[[], None]


@dataclass(frozen=True, slots=True)
class NavigationCommandResult:
    """Result returned by one navigation command request."""

    ok: bool
    message: str
    data: Mapping[str, Any] | None = None


class NavigationCommandService:
    """Execute navigation commands against navigation and routing controllers."""

    def __init__(
        self,
        controller: NavigationControllerIf,
        route_planning_controller: RoutePlanningControllerIf | None = None,
        *,
        geocoder: GeocoderIf | None = None,
        on_route_started: RouteStartedCallback | None = None,
        on_route_cancelled: RouteCancelledCallback | None = None,
        on_route_simulation_started: RouteSimulationStartedCallback | None = None,
        on_route_simulation_stopped: RouteSimulationStoppedCallback | None = None,
        prepare_host_location: Callable[[], str] | None = None,
    ) -> None:
        self._controller = controller
        self._route_planning_controller = route_planning_controller
        self._geocoder = geocoder
        self._on_route_started = on_route_started
        self._on_route_cancelled = on_route_cancelled
        self._on_route_simulation_started = on_route_simulation_started
        self._on_route_simulation_stopped = on_route_simulation_stopped
        self._prepare_host_location = prepare_host_location

    def execute(
        self, command: str, arguments: Mapping[str, Any] | None = None
    ) -> NavigationCommandResult:
        args = dict(arguments or {})
        if command == PREPARE_HOST_LOCATION_COMMAND:
            if self._prepare_host_location is None:
                return NavigationCommandResult(
                    False, "Host location sharing is unavailable on this device"
                )
            return NavigationCommandResult(
                True, "Location sharing ready", {"url": self._prepare_host_location()}
            )

        if command == CALIBRATE_STATIONARY_COMMAND:
            self._controller.calibrate_stationary(
                sample_count=int(args.get("sample_count", 100)),
                sample_interval_s=float(args.get("sample_interval_s", 0.01)),
            )
            return NavigationCommandResult(True, "Stationary calibration complete")

        if command == RESET_HEADING_COMMAND:
            self._controller.reset_heading(math.radians(float(args.get("heading_deg", 0.0))))
            return NavigationCommandResult(True, "Heading reset complete")

        if command in {CALCULATE_ROUTE_COMMAND, START_ROUTE_COMMAND}:
            return self._route_command(args, activate=command == START_ROUTE_COMMAND)

        if command == CANCEL_ROUTE_COMMAND:
            if self._on_route_cancelled is not None:
                self._on_route_cancelled()
            return NavigationCommandResult(True, "Active route cancelled")

        if command == SIMULATE_ROUTE_COMMAND:
            if self._on_route_simulation_started is None:
                return NavigationCommandResult(False, "Route simulation is not configured")
            try:
                time_scale = float(args.get("time_scale", 60.0))
                self._on_route_simulation_started(time_scale)
            except (TypeError, ValueError, RuntimeError) as error:
                return NavigationCommandResult(False, str(error))
            return NavigationCommandResult(True, f"Route simulation started at {time_scale:g}x")

        if command == STOP_ROUTE_SIMULATION_COMMAND:
            if self._on_route_simulation_stopped is None:
                return NavigationCommandResult(False, "Route simulation is not configured")
            self._on_route_simulation_stopped()
            return NavigationCommandResult(True, "Route simulation stopped")

        return NavigationCommandResult(False, f"Unknown navigation command: {command}")

    def _route_command(self, args: Mapping[str, Any], *, activate: bool) -> NavigationCommandResult:
        if self._route_planning_controller is None:
            return NavigationCommandResult(False, "Route planning is not configured")

        try:
            request = self._parse_route_request(args)
        except (KeyError, TypeError, ValueError) as error:
            return NavigationCommandResult(False, f"Invalid route request: {error}")

        route = self._route_planning_controller.calculate_route(request)
        if activate:
            if self._on_route_started is None:
                return NavigationCommandResult(False, "Route guidance is not configured")
            self._on_route_started(request, route)

        return NavigationCommandResult(
            True,
            "Route started" if activate else "Route calculated",
            data=self._route_data(route),
        )

    def _parse_route_request(self, args: Mapping[str, Any]) -> RouteRequest:
        origin = args.get("origin")
        destination = args.get("destination")
        if origin is None:
            origin = self._current_origin()
        if not isinstance(origin, Mapping):
            raise ValueError("origin object is required")

        if isinstance(destination, str):
            destination = self._geocode_destination(destination)
        if not isinstance(destination, Mapping):
            raise ValueError("destination object or address string is required")

        travel_mode_name = str(args.get("travel_mode", "AUTO")).upper()
        try:
            travel_mode = TravelMode[travel_mode_name]
        except KeyError as error:
            raise ValueError(f"Unsupported travel mode: {travel_mode_name}") from error

        return RouteRequest(
            origin=GeoPoint(
                latitude=float(origin["latitude"]), longitude=float(origin["longitude"])
            ),
            destination=GeoPoint(
                latitude=float(destination["latitude"]), longitude=float(destination["longitude"])
            ),
            travel_mode=travel_mode,
        )

    def _current_origin(self) -> Mapping[str, float]:
        state = self._controller.read_state()
        position = state.position
        if (
            position is None
            or not position.has_fix
            or position.is_cached
            or position.latitude_rad is None
            or position.longitude_rad is None
        ):
            raise ValueError("current live navigation position is unavailable")
        return {
            "latitude": math.degrees(position.latitude_rad),
            "longitude": math.degrees(position.longitude_rad),
        }

    def _geocode_destination(self, destination: str) -> Mapping[str, float]:
        if self._geocoder is None:
            raise ValueError("text destination requires geocoding to be configured")
        result = self._geocoder.geocode(destination)
        if result is None:
            raise ValueError(f"destination could not be resolved: {destination}")
        return {
            "latitude": result.latitude_deg,
            "longitude": result.longitude_deg,
        }

    @staticmethod
    def _route_data(route: RouteResult) -> Mapping[str, Any]:
        return {
            "operation_id": route.operation_id,
            "distance_miles": route.distance_miles,
            "duration_seconds": route.duration_seconds,
            "shape": [
                {"latitude": point.latitude, "longitude": point.longitude} for point in route.shape
            ],
            "maneuvers": [
                {
                    "instruction": maneuver.instruction,
                    "verbal_instruction": maneuver.verbal_instruction,
                    "distance_miles": maneuver.distance_miles,
                    "duration_seconds": maneuver.duration_seconds,
                    "begin_shape_index": maneuver.begin_shape_index,
                    "end_shape_index": maneuver.end_shape_index,
                }
                for maneuver in route.maneuvers
            ],
        }
