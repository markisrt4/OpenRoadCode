# SPDX-License-Identifier: MIT
"""Translate application route results into shared SI route geometry."""

from math import radians

from navigationforge.geospatial import GeoPoint
from navigationforge.route_geometry import RouteGeometry

from controllers.route_planning.route_planning_types import RouteResult


def route_geometry(route: RouteResult) -> RouteGeometry:
    """Convert degree-based route shape without copying routing policy."""
    return RouteGeometry(
        tuple(GeoPoint(radians(p.latitude), radians(p.longitude)) for p in route.shape),
        route.duration_seconds,
    )
