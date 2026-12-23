# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Decode the public automotive trip-state wire contract."""

import math
from collections.abc import Mapping
from typing import Any

from messaging.contracts.common import decode_timestamp

from .trip_state_message import TripStateData, TripStateMessage
from .trip_state_validator import validate_trip_state


def decode_trip_state(payload: Mapping[str, Any]) -> TripStateMessage:
    """Validate and decode an SI-native trip-state payload."""
    validate_trip_state(payload)
    data = payload["data"]

    def coordinate(name: str) -> float | None:
        if payload["version"] >= 4:
            value = data[f"{name}_rad"]
            return None if value is None else float(value)
        legacy = data[f"{name}_deg"]
        return None if legacy is None else math.radians(legacy)

    return TripStateMessage(
        version=payload["version"],
        timestamp=decode_timestamp(payload["timestamp"]),
        source=payload["source"],
        data=TripStateData(
            status=data["status"],
            started_at=None if data["started_at"] is None else decode_timestamp(data["started_at"]),
            ended_at=None if data["ended_at"] is None else decode_timestamp(data["ended_at"]),
            elapsed_s=data["elapsed_s"],
            moving_s=data["moving_s"],
            stopped_s=data["stopped_s"],
            distance_m=data["distance_m"],
            average_speed_m_s=data["average_speed_m_s"],
            maximum_speed_m_s=data["maximum_speed_m_s"],
            fuel_used_m3=data["fuel_used_m3"],
            instantaneous_fuel_consumption_m3_per_m=data["instantaneous_fuel_consumption_m3_per_m"],
            average_fuel_consumption_m3_per_m=data["average_fuel_consumption_m3_per_m"],
            estimated_range_m=data["estimated_range_m"],
            boost_time_s=data.get("boost_time_s", 0.0),
            boost_distance_m=data.get("boost_distance_m", 0.0),
            boost_fuel_used_m3=data.get("boost_fuel_used_m3", 0.0),
            peak_boost_pa=data.get("peak_boost_pa"),
            high_load_fuel_used_m3=data.get("high_load_fuel_used_m3", 0.0),
            start_latitude_rad=coordinate("start_latitude"),
            start_longitude_rad=coordinate("start_longitude"),
            current_latitude_rad=coordinate("current_latitude"),
            current_longitude_rad=coordinate("current_longitude"),
            end_latitude_rad=coordinate("end_latitude"),
            end_longitude_rad=coordinate("end_longitude"),
        ),
    )
