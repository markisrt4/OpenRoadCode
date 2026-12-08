# SPDX-License-Identifier: MIT
"""Regression tests for additive ADS-B telemetry."""

from math import pi

import pytest

from controllers.adsb.live_snapshot import _aircraft


def test_expanded_telemetry_without_position() -> None:
    point = _aircraft(
        {
            "icao": "ABC123",
            "altitude_ft": 10000,
            "squawk": "0123",
            "on_ground": False,
            "emergency_state": 0,
            "airspeed_kt": 100,
            "selected_heading_deg": 90,
            "selected_altitude_ft": 20000,
            "signal_dbfs": -18.5,
            "message_count": 42,
            "emitter_type_code": 4,
            "emitter_category": 7,
        }
    )
    assert point.position is None
    assert point.altitude_m == pytest.approx(3048)
    assert point.selected_altitude_m == pytest.approx(6096)
    assert point.selected_heading_rad == pytest.approx(pi / 2)
    assert point.airspeed_m_s == pytest.approx(100 * 1852 / 3600)
    assert point.squawk == "0123"
    assert point.on_ground is False
    assert point.emergency_state == 0
    assert point.signal_dbfs == -18.5
    assert point.message_count == 42
    assert point.emitter_category == 7


def test_legacy_and_invalid_optional_fields() -> None:
    legacy = _aircraft({"icao": "ABC123"})
    assert legacy.signal_dbfs is None
    assert legacy.on_ground is None
    point = _aircraft(
        {
            "icao": "ABC123",
            "squawk": "8888",
            "on_ground": 0,
            "emergency_state": 8,
            "message_count": True,
            "signal_dbfs": float("nan"),
        }
    )
    assert point.squawk is None
    assert point.on_ground is None
    assert point.emergency_state is None
    assert point.message_count is None
    assert point.signal_dbfs is None
