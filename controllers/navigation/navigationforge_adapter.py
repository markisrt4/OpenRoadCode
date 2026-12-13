# SPDX-License-Identifier: MIT

"""Translate vectors and injected orientation estimators at the library boundary."""

from __future__ import annotations

from math import degrees, radians
from typing import TYPE_CHECKING

from controllers.navigation.orientation_estimator_if import OrientationEstimatorIf
from hardware_io.imu import Vector3

if TYPE_CHECKING:
    from navigationforge.kinematics import Vector3 as ForgeVector
    from navigationforge.orientation_estimator_if import (
        Orientation as ForgeOrientation,
    )
    from navigationforge.orientation_estimator_if import (
        OrientationEstimatorIf as ForgeOrientationEstimatorIf,
    )


def to_forge_vector(vector: Vector3) -> ForgeVector:
    """Copy an ORC body-axis vector without changing its units or frame.

    @param vector ORC acceleration or angular velocity in SI units.
    @return Library vector with the same components.
    """
    from navigationforge.kinematics import Vector3 as ForgeVector

    return ForgeVector(vector.x, vector.y, vector.z)


def to_orc_vector(vector: ForgeVector) -> Vector3:
    """Copy a library body-axis vector into the ORC telemetry model.

    @param vector Library acceleration or angular velocity in SI units.
    @return ORC vector with the same components.
    """
    return Vector3(vector.x, vector.y, vector.z)


def adapt_orientation_estimator(estimator: OrientationEstimatorIf) -> ForgeOrientationEstimatorIf:
    """Adapt a degree-based estimator to the library's radians contract.

    @param estimator ORC estimator supplied by the caller.
    @return Library estimator interface that delegates lifecycle and updates to ORC.
    """
    from navigationforge.orientation_estimator_if import Orientation
    from navigationforge.orientation_estimator_if import (
        OrientationEstimatorIf as ForgeEstimator,
    )

    class LegacyEstimator(ForgeEstimator):
        def start(self, acceleration_mps2: ForgeVector) -> None:
            estimator.start(to_orc_vector(acceleration_mps2))

        def stop(self) -> None:
            estimator.stop()

        def update(
            self,
            acceleration_mps2: ForgeVector,
            angular_velocity_rad_s: ForgeVector,
            elapsed_s: float,
        ) -> ForgeOrientation:
            result = estimator.update(
                acceleration_mps2=to_orc_vector(acceleration_mps2),
                angular_velocity_rad_s=to_orc_vector(angular_velocity_rad_s),
                elapsed_s=elapsed_s,
            )
            return Orientation(
                radians(result.heading_deg), radians(result.pitch_deg), radians(result.roll_deg)
            )

        def reset_heading(self, heading_rad: float = 0.0) -> None:
            estimator.reset_heading(degrees(heading_rad))

    return LegacyEstimator()
