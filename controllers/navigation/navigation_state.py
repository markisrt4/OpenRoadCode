# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Navigation controller state types."""

from dataclasses import dataclass
from datetime import datetime

from navigationforge.navigation_state import (
    GpsState as GpsState,
    GroundMotionState as GroundMotionState,
    OrientationState as OrientationState,
    PositionState as PositionState,
)

from hardware_io.imu import Vector3


@dataclass(frozen=True, slots=True)
class NavigationState:
    """Represent one vehicle navigation solution sample."""

    timestamp: datetime
    heading_deg: float
    pitch_deg: float
    roll_deg: float
    acceleration_mps2: Vector3
    linear_acceleration_mps2: Vector3
    angular_velocity_rad_s: Vector3
    position: PositionState | None = None
    ground_motion: GroundMotionState | None = None

    @property
    def gps(self) -> PositionState | None:
        """Compatibility alias for legacy callers expecting ``state.gps``."""
        return self.position
