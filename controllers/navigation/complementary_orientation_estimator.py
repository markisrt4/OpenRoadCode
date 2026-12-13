# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Complementary-filter orientation estimation for a six-axis IMU."""

from __future__ import annotations

from math import degrees, radians

from controllers.navigation.navigationforge_adapter import to_forge_vector
from controllers.navigation.orientation_estimator_if import (
    Orientation,
    OrientationEstimatorIf,
)
from hardware_io.imu import Vector3


class ComplementaryOrientationEstimator(OrientationEstimatorIf):
    """Estimate relative orientation from acceleration and angular velocity."""

    def __init__(self, filter_time_constant_s: float = 0.5) -> None:
        from navigationforge.complementary_orientation_estimator import (
            ComplementaryOrientationEstimator as ForgeEstimator,
        )

        self._estimator = ForgeEstimator(filter_time_constant_s)

    def start(self, acceleration_mps2: Vector3) -> None:
        self._estimator.start(to_forge_vector(acceleration_mps2))

    def stop(self) -> None:
        self._estimator.stop()

    def update(
        self,
        acceleration_mps2: Vector3,
        angular_velocity_rad_s: Vector3,
        elapsed_s: float,
    ) -> Orientation:
        estimate = self._estimator.update(
            to_forge_vector(acceleration_mps2),
            to_forge_vector(angular_velocity_rad_s),
            elapsed_s,
        )
        return Orientation(
            degrees(estimate.heading_rad) % 360,
            degrees(estimate.pitch_rad),
            degrees(estimate.roll_rad),
        )

    def reset_heading(self, heading_deg: float = 0.0) -> None:
        self._estimator.reset_heading(radians(heading_deg))
