# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Valhalla implementation of the route-planning controller."""

from __future__ import annotations

import logging
from dataclasses import replace

from navigationforge.route_planning import RouteRequest, RouteResult
from navigationforge.route_provider import RouteProvider
from navigationforge.valhalla import ValhallaRouteCodec

from common.logging.structured import event, operation
from protocols.valhalla.valhalla_http_client import (
    ValhallaHttpClient,
)

LOGGER = logging.getLogger("navigation.routing")


class ValhallaRoutePlanningController(RouteProvider):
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
            response = self._client.route(ValhallaRouteCodec.encode_request(request))

            route = replace(ValhallaRouteCodec.decode_route(response), operation_id=operation_id)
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
