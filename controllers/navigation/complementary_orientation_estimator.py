# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""ORC compatibility adapter for the shared complementary orientation filter."""

from navigationforge.complementary_orientation_estimator import (
    ComplementaryOrientationEstimator as SharedEstimator,
)
from navigationforge.kinematics import Vector3 as SharedVector

from controllers.navigation.orientation_estimator_if import Orientation, OrientationEstimatorIf
from hardware_io.imu import Vector3


class ComplementaryOrientationEstimator(OrientationEstimatorIf):
    """Preserve ORC's orientation interface while delegating estimation."""

    def __init__(self, filter_time_constant_s: float = 0.5) -> None:
        self._estimator = SharedEstimator(filter_time_constant_s)

    def start(self, acceleration_mps2: Vector3) -> None:
        self._estimator.start(SharedVector(
            acceleration_mps2.x, acceleration_mps2.y, acceleration_mps2.z
        ))

    def stop(self) -> None:
        self._estimator.stop()

    def update(
        self,
        acceleration_mps2: Vector3,
        angular_velocity_rad_s: Vector3,
        elapsed_s: float,
    ) -> Orientation:
        result = self._estimator.update(
            SharedVector(acceleration_mps2.x, acceleration_mps2.y, acceleration_mps2.z),
            SharedVector(angular_velocity_rad_s.x, angular_velocity_rad_s.y, angular_velocity_rad_s.z),
            elapsed_s,
        )
        return Orientation(result.heading_deg, result.pitch_deg, result.roll_deg)

    def reset_heading(self, heading_deg: float = 0.0) -> None:
        self._estimator.reset_heading(heading_deg)
