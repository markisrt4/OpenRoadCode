# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Valhalla implementation of the route-planning controller."""

from __future__ import annotations

import logging
from dataclasses import replace
from math import degrees
from typing import Any

from navigationforge.route_planning import (
    GeoPoint,
    RouteManeuver,
    RouteRequest,
    RouteResult,
    RouteTurn,
    TravelMode,
)

from common.logging.structured import event, operation
from controllers.route_planning.route_planning_controller_if import (
    RoutePlanningControllerIf,
)
from protocols.valhalla.valhalla_http_client import (
    ValhallaHttpClient,
)

LOGGER = logging.getLogger("navigation.routing")


class ValhallaRoutePlanningController(RoutePlanningControllerIf):
    """Calculate routes using a Valhalla service."""

    def __init__(
        self,
        client: ValhallaHttpClient,
    ) -> None:
        self._client = client

        self._is_available = False
        self._status_message: str | None = "Valhalla availability has not been checked"

        self._refresh_status()

    @property
    def is_available(self) -> bool:
        return self._is_available

    @property
    def status_message(self) -> str | None:
        return self._status_message

    def calculate_route(
        self,
        request: RouteRequest,
    ) -> RouteResult:
        """Calculate a route using Valhalla."""

        with operation() as operation_id:
            return self._calculate_route(request, operation_id)

    def _calculate_route(self, request: RouteRequest, operation_id: str) -> RouteResult:
        event(
            LOGGER,
            logging.INFO,
            "route.requested",
            "Route requested",
            travel_mode=request.travel_mode.name,
        )
        try:
            response = self._client.route(self._create_route_request(request))

            route = replace(self._parse_route(response), operation_id=operation_id)
            event(
                LOGGER,
                logging.INFO,
                "route.calculated",
                "Route calculated",
                point_count=len(route.shape),
                duration_s=route.duration_s,
                distance_m=route.distance_m,
            )

            self._is_available = True
            self._status_message = None

            return route

        except Exception as exc:
            event(
                LOGGER,
                logging.ERROR,
                "route.failed",
                "Route calculation failed",
                exception_type=type(exc).__name__,
            )
            self._is_available = False
            self._status_message = f"Valhalla route calculation failed: {exc}"

            raise

    def _refresh_status(self) -> None:
        try:
            self._client.status()

            self._is_available = True
            self._status_message = None

        except Exception as exc:
            self._is_available = False
            self._status_message = f"Valhalla unavailable: {exc}"

            LOGGER.debug(
                "Valhalla availability check failed",
                exc_info=True,
            )

    @staticmethod
    def _create_route_request(
        request: RouteRequest,
    ) -> dict[str, Any]:
        return {
            "locations": [
                {
                    "lat": degrees(request.origin.latitude_rad),
                    "lon": degrees(request.origin.longitude_rad),
                    "type": "break",
                },
                {
                    "lat": degrees(request.destination.latitude_rad),
                    "lon": degrees(request.destination.longitude_rad),
                    "type": "break",
                },
            ],
            "costing": (ValhallaRoutePlanningController._costing_name(request.travel_mode)),
            "units": "miles",
            "language": "en-US",
        }

    @staticmethod
    def _costing_name(
        travel_mode: TravelMode,
    ) -> str:
        costing_names = {
            TravelMode.AUTO: "auto",
            TravelMode.BICYCLE: "bicycle",
            TravelMode.PEDESTRIAN: "pedestrian",
            TravelMode.MOTORCYCLE: "motorcycle",
        }

        return costing_names[travel_mode]

    @classmethod
    def _parse_route(
        cls,
        response: dict[str, Any],
    ) -> RouteResult:
        trip = response.get("trip")

        if not isinstance(trip, dict):
            raise ValueError("Valhalla response does not contain a trip")

        summary = trip.get("summary")

        if not isinstance(summary, dict):
            raise ValueError("Valhalla trip does not contain a summary")

        legs = trip.get("legs")

        if not isinstance(legs, list) or not legs:
            raise ValueError("Valhalla trip does not contain route legs")

        route_shape: list[GeoPoint] = []
        route_maneuvers: list[RouteManeuver] = []

        for leg in legs:
            if not isinstance(leg, dict):
                continue

            shape_offset = cls._append_leg_shape(route_shape, leg)
            if shape_offset is not None:
                cls._append_leg_maneuvers(route_maneuvers, leg, shape_offset)

        return RouteResult(
            distance_m=float(summary.get("length", 0.0)) * 1609.344,
            duration_s=float(summary.get("time", 0.0)),
            shape=tuple(route_shape),
            maneuvers=tuple(route_maneuvers),
        )

    @classmethod
    def _append_leg_shape(
        cls,
        route_shape: list[GeoPoint],
        leg: dict[str, Any],
    ) -> int | None:
        encoded_shape = leg.get("shape")
        if not isinstance(encoded_shape, str) or not encoded_shape:
            return None

        leg_shape = cls._decode_polyline6(encoded_shape)
        offset = len(route_shape)
        if route_shape and route_shape[-1] == leg_shape[0]:
            offset -= 1
            leg_shape = leg_shape[1:]
        route_shape.extend(leg_shape)
        return offset

    @classmethod
    def _append_leg_maneuvers(
        cls,
        route_maneuvers: list[RouteManeuver],
        leg: dict[str, Any],
        shape_offset: int,
    ) -> None:
        maneuvers = leg.get("maneuvers")

        if not isinstance(maneuvers, list):
            return

        for maneuver in maneuvers:
            parsed = cls._parse_maneuver(maneuver)

            if parsed is not None:
                route_maneuvers.append(
                    replace(
                        parsed,
                        begin_shape_index=parsed.begin_shape_index + shape_offset,
                        end_shape_index=parsed.end_shape_index + shape_offset,
                    )
                )

    @staticmethod
    def _parse_maneuver(
        maneuver: object,
    ) -> RouteManeuver | None:
        if not isinstance(maneuver, dict):
            return None

        instruction = maneuver.get("instruction")

        if not isinstance(instruction, str):
            return None

        verbal_instruction = maneuver.get("verbal_pre_transition_instruction")

        if not isinstance(
            verbal_instruction,
            str,
        ):
            verbal_instruction = None

        # Valhalla's numeric maneuver types are confined to this provider adapter.
        turn_type = maneuver.get("type")
        directions = {
            **dict.fromkeys((1, 2, 3, 7, 8, 17, 22, 25), RouteTurn.STRAIGHT),
            **dict.fromkeys((9, 10, 11, 18, 20, 23), RouteTurn.RIGHT),
            **dict.fromkeys((14, 15, 16, 19, 21, 24), RouteTurn.LEFT),
            **dict.fromkeys((12, 13), RouteTurn.U_TURN),
            **dict.fromkeys((26, 27), RouteTurn.ROUNDABOUT),
            **dict.fromkeys((4, 5, 6), RouteTurn.ARRIVE),
        }
        turn = (
            directions.get(turn_type, RouteTurn.UNKNOWN)
            if isinstance(turn_type, int) and not isinstance(turn_type, bool)
            else RouteTurn.UNKNOWN
        )
        names = maneuver.get("street_names", [])
        road_name = (
            next((name for name in names if isinstance(name, str) and name.strip()), None)
            if isinstance(names, list)
            else None
        )
        return RouteManeuver(
            turn=turn,
            road_name=road_name,
            instruction=instruction,
            verbal_instruction=verbal_instruction,
            distance_m=float(maneuver.get("length", 0.0)) * 1609.344,
            duration_s=float(maneuver.get("time", 0.0)),
            begin_shape_index=int(
                maneuver.get(
                    "begin_shape_index",
                    0,
                )
            ),
            end_shape_index=int(
                maneuver.get(
                    "end_shape_index",
                    0,
                )
            ),
        )

    @classmethod
    def _decode_polyline6(
        cls,
        encoded: str,
    ) -> list[GeoPoint]:
        """Decode a Valhalla six-digit encoded polyline."""

        points: list[GeoPoint] = []

        latitude = 0
        longitude = 0
        index = 0

        while index < len(encoded):
            latitude_delta, index = cls._decode_polyline_value(
                encoded,
                index,
            )

            longitude_delta, index = cls._decode_polyline_value(
                encoded,
                index,
            )

            latitude += latitude_delta
            longitude += longitude_delta

            points.append(
                GeoPoint.from_degrees(
                    latitude_deg=(latitude / 1_000_000.0),
                    longitude_deg=(longitude / 1_000_000.0),
                )
            )

        return points

    @staticmethod
    def _decode_polyline_value(
        encoded: str,
        index: int,
    ) -> tuple[int, int]:
        result = 0
        shift = 0

        while True:
            if index >= len(encoded):
                raise ValueError("Invalid Valhalla encoded polyline")

            value = ord(encoded[index]) - 63
            index += 1

            result |= (value & 0x1F) << shift

            shift += 5

            if value < 0x20:
                break

        if result & 1:
            delta = ~(result >> 1)
        else:
            delta = result >> 1

        return delta, index
