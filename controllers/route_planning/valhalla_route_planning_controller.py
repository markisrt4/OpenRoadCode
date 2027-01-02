# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Adapt NavigationForge Valhalla routes to the OpenRoadCode controller contract."""

from __future__ import annotations

import logging
from dataclasses import replace

from navigationforge.route_planning import RouteRequest, RouteResult
from navigationforge.route_provider import RouteProvider
from navigationforge.valhalla_provider import ValhallaRouteClient, ValhallaRouteProvider

from common.logging.structured import event, operation

LOGGER = logging.getLogger("navigation.routing")


class ValhallaRoutePlanningController(RouteProvider):
    """Attach ORC operation IDs and diagnostics to shared SI routes."""

    def __init__(self, client: ValhallaRouteClient) -> None:
        """Bind the HTTP client and probe for routing availability.
        @param self Route planning controller.
        @param client Client for Valhalla status and route requests.
        """
        self._provider = ValhallaRouteProvider(client)
        self._status_message: str | None = None
        if not self._provider.refresh_status():
            self._status_message = f"Valhalla unavailable: {self._provider.status_message}"
            LOGGER.debug("Valhalla availability check failed")

    @property
    def is_available(self) -> bool:
        """Return whether the last probe or route calculation succeeded.
        @param self Route planning controller.
        @return True if route planning is available.
        """
        return self._status_message is None

    @property
    def status_message(self) -> str | None:
        """Report the latest availability or route error.
        @param self Route planning controller.
        @return Error detail, or None when the provider is available.
        """
        return self._status_message

    def calculate_route(self, request: RouteRequest) -> RouteResult:
        """Calculate a route and attach the ORC operation ID.
        @param self Route planning controller.
        @param request Origin, destination and travel mode.
        @return Route in the shared SI representation.
        """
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
            route = self._provider.calculate_route(request)
            result = replace(route, operation_id=operation_id)
        except Exception as exc:
            self._status_message = f"Valhalla route calculation failed: {exc}"
            event(
                LOGGER,
                logging.ERROR,
                "route.failed",
                "Route calculation failed",
                exception_type=type(exc).__name__,
            )
            raise

        self._status_message = None
        event(
            LOGGER,
            logging.INFO,
            "route.calculated",
            "Route calculated",
            point_count=len(route.shape),
            duration_seconds=route.duration_s,
            distance_m=route.distance_m,
        )
        return result
