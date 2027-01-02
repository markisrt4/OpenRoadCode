# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Typed client for navigation service commands."""

from __future__ import annotations

import math
from typing import Any

import zmq
from navigationforge.geospatial import AltitudeReference
from navigationforge.route_planning import (
    GeoPoint,
    RouteManeuver,
    RouteRequest,
    RouteResult,
    RouteTurn,
    TravelMode,
)

from services.navigation.navigation_command_service import (
    CALCULATE_ROUTE_COMMAND,
    CALIBRATE_STATIONARY_COMMAND,
    CANCEL_ROUTE_COMMAND,
    PREPARE_HOST_LOCATION_COMMAND,
    RESET_HEADING_COMMAND,
    SIMULATE_ROUTE_COMMAND,
    START_ROUTE_COMMAND,
    STOP_ROUTE_SIMULATION_COMMAND,
)
from services.navigation.zeromq_navigation_command_server import (
    DEFAULT_NAVIGATION_COMMAND_ENDPOINT,
)
from ui.navigation.navigation_request_handler_if import NavigationRequestHandlerIf


class NavigationCommandUnavailableError(RuntimeError):
    """Raised when the navigation command service cannot be reached."""


class NavigationCommandError(RuntimeError):
    """Raised when the navigation service rejects a command."""


class NavigationCommandClient(NavigationRequestHandlerIf):
    """Send typed commands to the navigation service over ZeroMQ."""

    def __init__(
        self,
        endpoint: str = DEFAULT_NAVIGATION_COMMAND_ENDPOINT,
        *,
        timeout_ms: int = 2000,
    ) -> None:
        self._endpoint = endpoint
        self._timeout_ms = timeout_ms

    def request_stationary_calibration(self) -> None:
        """Ask the navigation service to collect samples and calibrate the IMU."""
        self._request(CALIBRATE_STATIONARY_COMMAND, {})

    def request_heading_reset(self) -> None:
        """Reset the relative heading to zero through the navigation service."""
        self._request(RESET_HEADING_COMMAND, {})

    def calculate_route(self, request: RouteRequest) -> RouteResult:
        """Calculate a route through the navigation service."""
        response = self._request(
            CALCULATE_ROUTE_COMMAND,
            {
                "origin": self._encode_point(request.origin),
                "destination": self._encode_point(request.destination),
                "travel_mode": request.travel_mode.name,
            },
        )
        return self._route_from_response(response)

    def prepare_host_location(self) -> str:
        response = self._request(PREPARE_HOST_LOCATION_COMMAND, {})
        return str(response.get("data", {}).get("url", ""))

    def calculate_route_to(
        self,
        destination: str,
        *,
        travel_mode: TravelMode = TravelMode.AUTO,
    ) -> RouteResult:
        """Calculate a route from the current position to a text destination."""
        response = self._request(
            CALCULATE_ROUTE_COMMAND,
            {
                "destination": destination,
                "travel_mode": travel_mode.name,
            },
        )
        return self._route_from_response(response)

    def start_route(
        self,
        destination: GeoPoint,
        *,
        travel_mode: TravelMode = TravelMode.AUTO,
    ) -> RouteResult:
        """Start guidance to a coordinate from the current navigation position."""
        response = self._request(
            START_ROUTE_COMMAND,
            {
                "destination": self._encode_point(destination),
                "travel_mode": travel_mode.name,
            },
        )
        return self._route_from_response(response)

    def cancel_route(self) -> None:
        """Cancel the active navigation route."""
        self._request(CANCEL_ROUTE_COMMAND, {})

    def start_route_to(
        self,
        destination: str,
        *,
        travel_mode: TravelMode = TravelMode.AUTO,
    ) -> RouteResult:
        """Resolve a text destination and start guidance from the current position."""
        response = self._request(
            START_ROUTE_COMMAND,
            {
                "destination": destination,
                "travel_mode": travel_mode.name,
            },
        )
        return self._route_from_response(response)

    def simulate_active_route(self, *, time_scale: float = 60.0) -> None:
        """Play the active route through the service's position source."""
        self._request(SIMULATE_ROUTE_COMMAND, {"time_scale": time_scale})

    def stop_route_simulation(self) -> None:
        """Return the navigation input to its normal configured source."""
        self._request(STOP_ROUTE_SIMULATION_COMMAND, {})

    @classmethod
    def _route_from_response(cls, response: dict[str, Any]) -> RouteResult:
        data = response.get("data")
        if not isinstance(data, dict):
            raise NavigationCommandError("Route response did not contain route data")
        return cls._decode_route(data)

    def _request(self, command: str, arguments: dict[str, Any]) -> dict[str, Any]:
        context = zmq.Context()
        socket = context.socket(zmq.REQ)
        socket.setsockopt(zmq.LINGER, 0)
        socket.setsockopt(zmq.SNDTIMEO, self._timeout_ms)
        socket.setsockopt(zmq.RCVTIMEO, self._timeout_ms)
        try:
            socket.connect(self._endpoint)
            socket.send_json({"command": command, "arguments": arguments})
            response = socket.recv_json()
        except (zmq.Again, zmq.ZMQError, ValueError) as error:
            raise NavigationCommandUnavailableError(
                f"Navigation command service unavailable at {self._endpoint}"
            ) from error
        finally:
            socket.close(linger=0)
            context.term()

        if not isinstance(response, dict):
            raise NavigationCommandError("Navigation service returned an invalid response")
        if not response.get("ok", False):
            raise NavigationCommandError(str(response.get("message", "Navigation command failed")))
        return response

    @staticmethod
    def _encode_point(point: GeoPoint) -> dict[str, float | str | None]:
        return {
            "latitude_rad": point.latitude_rad,
            "longitude_rad": point.longitude_rad,
            "altitude_m": point.altitude_m,
            "altitude_reference": point.altitude_reference.value,
        }

    @staticmethod
    def _decode_route(data: dict[str, Any]) -> RouteResult:
        try:
            version = data.get("schema_version", 1)
            if type(version) is not int or version not in (1, 2):
                raise ValueError("Unsupported route schema version")
            if version == 1:
                shape = tuple(
                    GeoPoint.from_degrees(float(point["latitude"]), float(point["longitude"]))
                    for point in data["shape"]
                )
            else:
                shape = tuple(
                    GeoPoint(
                        float(point["latitude_rad"]),
                        float(point["longitude_rad"]),
                        None if point.get("altitude_m") is None else float(point["altitude_m"]),
                        AltitudeReference(point.get("altitude_reference", "unknown")),
                    )
                    for point in data["shape"]
                )

            def nonnegative(value: Any) -> float:
                number = float(value)
                if isinstance(value, bool) or not math.isfinite(number) or number < 0:
                    raise ValueError("Route measures must be finite and nonnegative")
                return number

            def distance_m(record: dict[str, Any]) -> float:
                if version == 1:
                    return nonnegative(float(record["distance_miles"]) * 1609.344)
                return nonnegative(record["distance_m"])

            duration_key = "duration_seconds" if version == 1 else "duration_s"
            maneuvers = tuple(
                RouteManeuver(
                    instruction=str(item["instruction"]),
                    verbal_instruction=(
                        None
                        if item.get("verbal_instruction") is None
                        else str(item["verbal_instruction"])
                    ),
                    distance_m=distance_m(item),
                    duration_s=nonnegative(item[duration_key]),
                    begin_shape_index=int(item["begin_shape_index"]),
                    end_shape_index=int(item["end_shape_index"]),
                    turn=RouteTurn(item.get("turn", "unknown")),
                    road_name=item.get("road_name"),
                )
                for item in data["maneuvers"]
            )
            return RouteResult(
                distance_m=distance_m(data),
                duration_s=nonnegative(data[duration_key]),
                operation_id=data.get("operation_id"),
                shape=shape,
                maneuvers=maneuvers,
            )
        except (KeyError, TypeError, ValueError) as error:
            raise NavigationCommandError(f"Invalid route response: {error}") from error
