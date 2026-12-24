"""SDRForge-compatible snapshots at the ORC boundary."""

from dataclasses import dataclass
from math import degrees

import pytest

from controllers.adsb.aircraft_snapshot_adapter import aircraft_from_snapshot


@dataclass(frozen=True)
class Track:
    icao: str = "ABCDEF"
    latitude: float = 42.5
    longitude: float = -83.0
    altitude_ft: int = 10000
    heading_deg: float = 90
    speed_kt: float = 200
    vertical_rate_fpm: int = 600
    callsign: str = "TEST"
    last_seen: float = 3.0


def test_tracker_dataclass_conversion() -> None:
    aircraft = aircraft_from_snapshot([Track()])[0]
    assert aircraft.position is not None
    assert degrees(aircraft.position.latitude_rad) == pytest.approx(42.5)
    assert aircraft.position.altitude_m == pytest.approx(3048)
    assert aircraft.speed_m_s == pytest.approx(200 * 1852 / 3600)
    assert aircraft.vertical_speed_m_s == pytest.approx(600 * 0.3048 / 60)


def test_unknown_position() -> None:
    aircraft = aircraft_from_snapshot([{"icao": "ABCDEF", "latitude": None, "longitude": None}])[0]
    assert aircraft.position is None


def test_snapshot_motion_uses_si_velocity_and_preserves_sample_time() -> None:
    from math import pi

    from controllers.adsb.aircraft_motion_adapter import aircraft_motion

    aircraft = aircraft_from_snapshot([Track()])[0]
    assert aircraft.heading_rad == pytest.approx(pi / 2)
    sample = aircraft_motion(aircraft)
    assert sample is not None
    assert sample.timestamp_s == 3.0
    assert sample.velocity_m_s is not None
    assert sample.velocity_m_s.x == pytest.approx(0, abs=1e-10)
    assert sample.velocity_m_s.y == pytest.approx(200 * 1852 / 3600)
    assert sample.velocity_m_s.z == pytest.approx(-600 * 0.3048 / 60)
    assert sample.orientation is None
