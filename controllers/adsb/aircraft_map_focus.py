# SPDX-License-Identifier: MIT
"""One-shot aircraft map framing, independent of renderer and UI toolkit."""

from math import asinh, isfinite, log2, pi, tan

from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.navigation.map_request_handler_if import MapRequestHandlerIf
from ui.navigation.map_ui_if import GeoPoint


def focus_aircraft(handler: MapRequestHandlerIf, aircraft: tuple[AircraftPoint, ...]) -> bool:
    """Center on valid tracks and estimate a conservative overview zoom."""
    points = [
        item.position
        for item in aircraft
        if item.position is not None
        and isfinite(item.position.latitude_rad)
        and isfinite(item.position.longitude_rad)
        and abs(item.position.latitude_rad) <= 85 * pi / 180
        and abs(item.position.longitude_rad) <= pi
    ]
    if not points:
        return False
    longitudes = sorted(point.longitude_rad % (2 * pi) for point in points)
    gaps = [
        (longitudes[(i + 1) % len(longitudes)] - value) % (2 * pi)
        for i, value in enumerate(longitudes)
    ]
    if len(longitudes) == 1:
        span = 0.0
        center_lon = longitudes[0]
    else:
        gap_index = max(range(len(gaps)), key=gaps.__getitem__)
        span = 2 * pi - gaps[gap_index] if any(gaps) else 0.0
        center_lon = longitudes[(gap_index + 1) % len(longitudes)] + span / 2
    latitudes = [point.latitude_rad for point in points]
    south, north = min(latitudes), max(latitudes)
    mercator_span = asinh(tan(north)) - asinh(tan(south))
    fraction = max(span, mercator_span) / (2 * pi)
    zoom = min(12.0, max(0.0, log2(0.5 / max(fraction, 1e-9))))
    handler.request_follow(False)
    handler.request_center_on(GeoPoint((south + north) / 2, (center_lon + pi) % (2 * pi) - pi))
    handler.request_zoom(zoom)
    return True
