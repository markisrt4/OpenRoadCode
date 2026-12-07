# SPDX-License-Identifier: MIT
"""Convert aircraft presentation telemetry to source-independent motion."""

import math

from navigationforge.geospatial import AltitudeReference, GeoPoint
from navigationforge.kinematics import MotionSample, Vector3

from ui.adsb.aircraft_overlay_state import AircraftPoint


def aircraft_motion(aircraft: AircraftPoint, *, source_id: str = "adsb") -> MotionSample | None:
    """Convert a timestamped fix without inventing attitude or missing velocity."""
    point, timestamp = aircraft.position, aircraft.last_seen
    if point is None or timestamp is None or not math.isfinite(timestamp):
        return None
    altitude = aircraft.gnss_altitude_m
    reference = AltitudeReference.ELLIPSOID
    if altitude is None or not math.isfinite(altitude):
        altitude = aircraft.altitude_m
        reference = AltitudeReference.UNKNOWN
    if altitude is None:
        altitude = point.altitude_m
    if altitude is not None and not math.isfinite(altitude):
        altitude = None
    velocity = None
    speed, course, climb = (aircraft.speed_m_s, aircraft.heading_rad, aircraft.vertical_speed_m_s)
    if (
        speed is not None
        and course is not None
        and climb is not None
        and math.isfinite(speed)
        and speed >= 0
        and math.isfinite(course)
        and math.isfinite(climb)
    ):
        velocity = Vector3(speed * math.cos(course), speed * math.sin(course), -climb)
    try:
        return MotionSample(
            aircraft.icao,
            source_id,
            timestamp,
            GeoPoint(point.latitude_rad, point.longitude_rad, altitude, reference),
            velocity,
        )
    except ValueError:
        return None
