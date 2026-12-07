# SPDX-License-Identifier: MIT
"""Session timing and geometry from ADS-B through the renderer-neutral contract."""

from dataclasses import replace
from math import cos, pi, sin
from unittest.mock import Mock

import pytest
from navigationforge.geospatial import distance_m
from navigationforge.kinematics import Provenance
from navigationforge.orientation import Quaternion

from controllers.adsb.aircraft_camera_controller import AircraftCameraController, camera_frame
from controllers.adsb.aircraft_motion_adapter import aircraft_motion
from controllers.adsb.aircraft_overlay_controller import AircraftOverlayController
from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.navigation import GeoPoint
from ui.navigation.aircraft_camera_if import AircraftCameraBackend, AircraftCameraMode


def _plane(*, simulated: bool = False) -> AircraftPoint:
    return AircraftPoint(
        "AABBCC",
        GeoPoint(0.7, -1.4),
        speed_m_s=110,
        heading_rad=0,
        vertical_speed_m_s=4,
        last_seen=500.0,
        altitude_m=1000,
        simulated=simulated,
    )


def _backend() -> Mock:
    backend = Mock(spec=AircraftCameraBackend)
    backend.aircraft_camera_limit.return_value = ""
    backend.update_aircraft_camera.return_value = ""
    return backend


@pytest.mark.parametrize("simulated", [False, True])
def test_session_interpolates_then_expires_on_the_local_clock(simulated: bool) -> None:
    clock = Mock(return_value=20.0)
    backend = _backend()
    session = AircraftCameraController(backend, clock=clock)
    first = _plane(simulated=simulated)
    session.observe(first)
    session.request(AircraftCameraMode.COCKPIT)
    backend.begin_aircraft_camera.assert_called_once_with(AircraftCameraMode.COCKPIT)

    clock.return_value = 21.0
    assert first.position is not None
    later = replace(first.position, latitude_rad=0.7001)
    second = replace(first, position=later, heading_rad=0.02, last_seen=501)
    session.observe(second)
    session.tick()
    frame = backend.update_aircraft_camera.call_args.args[0]
    assert first.position.latitude_rad < frame.position.latitude_rad < later.latitude_rad
    assert frame.estimated_attitude and frame.pitch_rad > 0
    assert "Estimated" in session.state.status
    clock.return_value = 21.65
    session.tick()
    assert backend.update_aircraft_camera.call_args.args[0].roll_rad > 0

    clock.return_value = 31.1
    session.tick()
    backend.end_aircraft_camera.assert_called_once()
    assert session.state.mode is None
    assert "expired" in session.state.status


def test_camera_geometry_uses_si_and_retains_measured_attitude() -> None:
    sample = aircraft_motion(_plane())
    assert sample is not None
    chase = camera_frame(AircraftCameraMode.CHASE, sample, 0)
    assert chase is not None
    assert chase.position.latitude_rad < sample.position.latitude_rad
    assert chase.position.altitude_m == pytest.approx(1000 + 180 * sin(0.22))
    assert distance_m(chase.position, sample.position) == pytest.approx(180 * cos(0.22), abs=1)
    assert chase.pitch_rad < 0
    orbit = camera_frame(AircraftCameraMode.ORBIT, sample, 8)
    assert orbit is not None
    assert orbit.position.longitude_rad < sample.position.longitude_rad
    assert orbit.heading_rad == pytest.approx(pi / 2, abs=0.001)
    assert orbit.position.altitude_m == 1315
    measured = replace(
        sample,
        orientation=Quaternion.from_euler(0.2, 0.1, 0.4),
        orientation_frame=sample.frame,
        orientation_provenance=Provenance.MEASURED,
    )
    cockpit = camera_frame(AircraftCameraMode.COCKPIT, measured, 0)
    assert cockpit is not None
    assert not cockpit.estimated_attitude
    assert cockpit.roll_rad == pytest.approx(0.2)
    assert cockpit.heading_rad == pytest.approx(0.4)


def test_selection_switch_and_expiration_return_to_navigation() -> None:
    backend, details = _backend(), Mock()
    overlay = AircraftOverlayController(Mock())
    overlay.attach_aircraft_camera(backend)
    overlay.set_ui(details)
    first = _plane()
    overlay.set_aircraft((first, replace(first, icao="FFEEDD")))
    overlay.request_aircraft_selection(first.icao)
    overlay.request_selected_aircraft_follow(True)
    overlay.poll_aircraft_camera()
    assert details.set_aircraft_details_state.call_args.args[0].following
    overlay.request_aircraft_selection("FFEEDD")
    assert backend.end_aircraft_camera.call_count == 1

    overlay.request_aircraft_camera(AircraftCameraMode.ORBIT)
    overlay.set_aircraft(())
    assert backend.end_aircraft_camera.call_count == 2
    assert not details.set_aircraft_details_state.call_args.args[0].expanded


def test_unavailable_capabilities_invalid_telemetry_and_renderer_failure() -> None:
    backend = _backend()
    session = AircraftCameraController(backend)
    session.observe(replace(_plane(), speed_m_s=float("nan")))
    session.request(AircraftCameraMode.COCKPIT)
    backend.begin_aircraft_camera.assert_not_called()
    assert "track or speed" in session.state.status
    session.observe(replace(_plane(), last_seen=501))
    backend.aircraft_camera_limit.return_value = "3D disabled"
    session.request(AircraftCameraMode.FREE_LOOK)
    assert session.state.status == "3D disabled"
    backend.aircraft_camera_limit.return_value = ""
    session.request(AircraftCameraMode.OVERHEAD)
    backend.update_aircraft_camera.return_value = "Native renderer restarted"
    session.tick()
    assert session.state.status == "Native renderer restarted"
    assert session.state.mode is None
    backend.end_aircraft_camera.assert_called_once()


def test_publisher_restart_clears_track_even_when_icao_is_reused() -> None:
    backend = _backend()
    session = AircraftCameraController(backend)
    session.observe(replace(_plane(), publisher_id="first"))
    session.request(AircraftCameraMode.CHASE)
    session.observe(replace(_plane(), publisher_id="second", last_seen=1.0))
    backend.end_aircraft_camera.assert_called_once()
    session.request(AircraftCameraMode.OVERHEAD)
    assert session.state.mode is AircraftCameraMode.OVERHEAD


def test_delayed_pose_interpolates_across_rapid_observations() -> None:
    backend = _backend()
    clock = Mock()
    session = AircraftCameraController(backend, clock=clock)
    for index in range(5):
        clock.return_value = 20 + index * 0.2
        session.observe(
            replace(
                _plane(), position=GeoPoint(0.7 + index * 0.0001, -1.4), last_seen=500 + index * 0.2
            )
        )
    session.request(AircraftCameraMode.OVERHEAD)
    session.tick()
    earlier = backend.update_aircraft_camera.call_args.args[0].position.latitude_rad
    assert 0.7 < earlier < 0.7001
    clock.return_value = 20.9
    session.tick()
    assert earlier < backend.update_aircraft_camera.call_args.args[0].position.latitude_rad < 0.7002
