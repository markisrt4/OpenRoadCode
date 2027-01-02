# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Tests for hardware-free navigation simulation."""

import math
import unittest

from controllers.navigation import SimulatedNavigationController


class SimulatedNavigationControllerTest(unittest.TestCase):
    def test_generates_changing_motion_and_valid_position(self) -> None:
        controller = SimulatedNavigationController()
        controller.start()

        first = controller.read_state()
        second = controller.read_state()

        self.assertNotEqual(first.heading_rad, second.heading_rad)
        self.assertNotEqual(first.roll_rad, second.roll_rad)
        self.assertIsNotNone(second.position)
        self.assertTrue(second.position.has_fix)
        self.assertEqual(second.position.source, "simulation")
        self.assertIsNotNone(second.ground_motion)
        self.assertIsNotNone(second.ground_motion.speed_mps)
        self.assertEqual(second.ground_motion.source, "simulation")

    def test_supports_calibration_and_heading_reset(self) -> None:
        controller = SimulatedNavigationController()
        controller.start()

        calibration = controller.calibrate_stationary(sample_count=25)
        controller.reset_heading()
        state = controller.read_state()

        self.assertEqual(calibration.sample_count, 25)
        self.assertAlmostEqual(state.heading_rad, math.radians(1.5))


if __name__ == "__main__":
    unittest.main()
