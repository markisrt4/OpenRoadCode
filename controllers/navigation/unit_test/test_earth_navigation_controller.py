"""Verify SI telemetry conversion and follow behavior without a live browser."""

import math
import unittest
from unittest.mock import Mock

from controllers.navigation.earth_navigation_controller import EarthNavigationController
from messaging.contracts.common.timestamp import Timestamp
from messaging.contracts.navigation import (
    MotionStateData,
    MotionStateMessage,
    PositionStateData,
    PositionStateMessage,
)


def position_message(
    latitude: float | None = None, longitude: float | None = None
) -> PositionStateMessage:
    return PositionStateMessage(
        1,
        Timestamp(0, 0),
        "test",
        PositionStateData(latitude, longitude, 200, None, None, None, 6, False),
    )


class EarthNavigationControllerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.bridge, self.camera = Mock(), Mock()
        self.bridge.registration_count.return_value = 0
        self.controller = EarthNavigationController(
            bridge=self.bridge, camera=self.camera, dispatcher=Mock()
        )
        self.controller._on_position(position_message(math.radians(42), math.radians(-83)))
        self.controller._on_motion(
            MotionStateMessage(
                1,
                Timestamp(0, 0),
                "test",
                MotionStateData(None, 12, math.pi / 2, None, None, False),
            )
        )

    def test_position_and_motion_are_converted_only_at_browser_boundary(self) -> None:
        self.controller.tick()
        self.bridge.push_position.assert_called_once_with(
            42.0, -83.0, altitude_m=200, accuracy_m=6, heading_deg=90.0, speed_m_s=12
        )
        self.camera.activate_location_tracking.assert_called_once()

    def test_manual_pan_suspends_follow_until_recenter(self) -> None:
        self.controller.request_pan_screen(160, 80)
        self.controller.tick()
        self.bridge.push_position.assert_not_called()
        self.camera.pan.assert_called_once_with(right=1.0, up=0.5)
        self.controller.request_recenter()
        self.bridge.push_position.assert_called_once()

    def test_invalid_position_does_not_replay_stale_fix(self) -> None:
        self.controller._on_position(position_message())
        self.controller.tick()
        self.bridge.push_position.assert_not_called()

    def test_page_not_ready_retries_without_activating_tracking(self) -> None:
        self.bridge.install.return_value = False
        self.assertFalse(self.controller.tick())
        self.bridge.push_position.assert_not_called()
        self.camera.activate_location_tracking.assert_not_called()

    def test_delivered_fix_is_not_reported_as_tracking_before_earth_subscribes(self) -> None:
        self.assertFalse(self.controller.tick())
        self.assertFalse(self.controller.tick())
        self.camera.activate_location_tracking.assert_called_once()
        self.assertIn("location control", self.controller.status)
        self.bridge.registration_count.return_value = 1
        self.assertTrue(self.controller.tick())

    def test_location_control_is_retried_after_page_load(self) -> None:
        from unittest.mock import patch

        with patch(
            "controllers.navigation.earth_navigation_controller.time.monotonic", side_effect=[0, 6]
        ):
            self.controller.tick()
            self.controller.tick()
        self.assertEqual(self.camera.activate_location_tracking.call_count, 2)

    def test_no_coordinates_reports_gps_problem(self) -> None:
        self.controller._on_position(position_message())
        self.assertFalse(self.controller.tick())
        self.assertIn("ORC GPS coordinates", self.controller.status)

    def test_recenter_clicks_location_even_when_watch_is_already_registered(self) -> None:
        self.bridge.registration_count.return_value = 1
        self.controller.request_recenter()
        self.camera.activate_location_tracking.assert_called_once()
