"""Exercise live camera selection without radio hardware or a renderer."""

from dataclasses import replace

from controllers.adsb.aircraft_camera_controller import AircraftCameraController
from ui.adsb.aircraft_overlay_state import AircraftOverlayState, AircraftPoint
from ui.navigation import GeoPoint


def test_follow_requires_fresh_selected_aircraft() -> None:
    camera = AircraftCameraController()
    aircraft = AircraftPoint(
        "ABC123",
        GeoPoint(0, 0, 1200),
        speed_m_s=100,
        heading_rad=0,
        vertical_speed_m_s=0,
        last_seen=2.0,
    )
    state = AircraftOverlayState(enabled=True, aircraft=(aircraft,), follow_icao="ABC123")
    first = camera.update(state, 100)
    assert first is not None
    second = camera.update(state, 101)
    assert second is not None
    assert second.position.latitude_rad > first.position.latitude_rad
    assert camera.update(state, 111) is None
    assert camera.update(replace(state, follow_icao=None), 112) is None
