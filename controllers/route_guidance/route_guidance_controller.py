# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Route progress and maneuver guidance independent of position transport."""

from __future__ import annotations

from navigationforge.geospatial import distance_m
from navigationforge.route_geometry import RouteGeometry
from navigationforge.route_planning import GeoPoint, RouteResult

from .route_guidance_types import RouteGuidanceState

_PROGRESS_EPSILON_M = 0.001609344


class RouteGuidanceController:
    """Track progress along one calculated route."""

    def __init__(
        self,
        route: RouteResult,
        *,
        off_route_threshold_m: float = 80.4672,
        on_route_threshold_m: float | None = None,
        arrival_threshold_m: float = 48.28032,
    ) -> None:
        if off_route_threshold_m <= 0.0:
            raise ValueError("off_route_threshold_m must be positive")
        if arrival_threshold_m <= 0.0:
            raise ValueError("arrival_threshold_m must be positive")

        if on_route_threshold_m is None:
            on_route_threshold_m = off_route_threshold_m * 0.6
        if on_route_threshold_m <= 0.0:
            raise ValueError("on_route_threshold_m must be positive")
        if on_route_threshold_m > off_route_threshold_m:
            raise ValueError("on_route_threshold_m must not exceed off_route_threshold_m")

        self._off_route_threshold_m = off_route_threshold_m
        self._on_route_threshold_m = on_route_threshold_m
        self._arrival_threshold_m = arrival_threshold_m
        self._route: RouteResult
        self._geometry: RouteGeometry
        self._furthest_progress_m: float
        self._off_route: bool
        self.replace_route(route)

    def replace_route(self, route: RouteResult) -> None:
        """Replace the active route and reset route-relative guidance state."""
        if len(route.shape) < 2:
            raise ValueError("route shape must contain at least two points")

        self._geometry = route.geometry()
        self._route = route
        self._furthest_progress_m = 0.0
        self._off_route = False

    def update(self, position: GeoPoint) -> RouteGuidanceState:
        """Update guidance using the latest geographic position."""
        projection = self._geometry.project(position)
        progress = max(
            self._furthest_progress_m,
            projection.distance_along_route_m,
        )
        destination_distance = distance_m(position, self._geometry.shape[-1])
        if destination_distance == 0.0:
            # At the destination, use the exact cumulative length instead of the projection.
            progress = self._geometry.length_m
        self._furthest_progress_m = progress

        remaining = max(0.0, self._geometry.length_m - progress)
        route_complete = destination_distance <= self._arrival_threshold_m
        self._off_route = self._update_off_route_state(
            projection.distance_from_route_m,
            route_complete=route_complete,
        )

        maneuver_index = self._maneuver_index_for_progress(progress)
        maneuver = None if maneuver_index is None else self._route.maneuvers[maneuver_index]
        distance_to_maneuver = (
            None
            if maneuver is None
            else max(
                0.0,
                self._distance_at_shape_index(maneuver.end_shape_index) - progress,
            )
        )

        return RouteGuidanceState(
            distance_along_route_m=progress,
            distance_remaining_m=remaining,
            distance_from_route_m=projection.distance_from_route_m,
            current_maneuver_index=maneuver_index,
            current_maneuver=maneuver,
            distance_to_maneuver_m=distance_to_maneuver,
            off_route=self._off_route,
            route_complete=route_complete,
        )

    def _update_off_route_state(
        self,
        distance_from_route_m: float,
        *,
        route_complete: bool,
    ) -> bool:
        if route_complete:
            return False
        if self._off_route:
            return distance_from_route_m > self._on_route_threshold_m
        return distance_from_route_m > self._off_route_threshold_m

    def _maneuver_index_for_progress(self, progress: float) -> int | None:
        """Return the maneuver whose shape interval contains progress."""
        if not self._route.maneuvers:
            return None

        for index, maneuver in enumerate(self._route.maneuvers):
            end_distance = self._distance_at_shape_index(maneuver.end_shape_index)
            is_last = index == len(self._route.maneuvers) - 1
            if is_last or progress < end_distance - _PROGRESS_EPSILON_M:
                return index

        return len(self._route.maneuvers) - 1

    def _distance_at_shape_index(self, index: int) -> float:
        distances_m = self._geometry.cumulative_distances_m
        return distances_m[min(max(index, 0), len(distances_m) - 1)]
