# SPDX-License-Identifier: MIT
"""Adapt existing offline geocoding and routing contracts for appointments."""

from navigationforge.route_planning import GeoPoint as RoutePoint
from navigationforge.route_planning import RouteRequest

from controllers.navigation.geocoder_if import GeocoderIf
from controllers.route_planning.route_planning_controller_if import RoutePlanningControllerIf
from ui.navigation.map_ui_if import GeoPoint


def resolve_appointment_address(geocoder: GeocoderIf, location: str) -> tuple[GeoPoint, ...]:
    """Return address candidates without accepting street-level approximations.

    @param geocoder Existing geocoding contract.
    @param location Calendar location text.
    @return Candidate address coordinates.
    """
    return tuple(
        result.position for result in geocoder.geocode(location) if result.source == "address"
    )


def estimate_appointment_route(
    router: RoutePlanningControllerIf, origin: GeoPoint, destination: GeoPoint
) -> float:
    """Calculate travel duration without changing active guidance.

    @param router Independent route calculation controller.
    @param origin Current geographic position in radians.
    @param destination Appointment destination in radians.
    @return Estimated travel duration in seconds.
    """
    request = RouteRequest(
        RoutePoint(origin.latitude_rad, origin.longitude_rad),
        RoutePoint(destination.latitude_rad, destination.longitude_rad),
    )
    return router.calculate_route(request).duration_s
