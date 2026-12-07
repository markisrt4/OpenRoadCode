# SPDX-License-Identifier: MIT
"""SI snapshots and semantic requests for tracked aircraft camera sessions."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from ui.navigation.map_ui_if import GeoPoint


class AircraftCameraMode(StrEnum):
    OVERHEAD = "Overhead"
    CHASE = "Chase"
    COCKPIT = "Cockpit"
    ORBIT = "Orbit"
    FREE_LOOK = "Free-look"


@dataclass(frozen=True, slots=True)
class AircraftCameraOption:
    mode: AircraftCameraMode
    reason: str = ""


@dataclass(frozen=True, slots=True)
class AircraftCameraState:
    mode: AircraftCameraMode | None = None
    options: tuple[AircraftCameraOption, ...] = ()
    status: str = ""


@dataclass(frozen=True, slots=True)
class AircraftCameraFrame:
    mode: AircraftCameraMode
    position: GeoPoint
    heading_rad: float = 0.0
    pitch_rad: float = 0.0  # Positive above the horizon.
    roll_rad: float = 0.0
    estimated_attitude: bool = False


class AircraftCameraBackend(Protocol):
    def aircraft_camera_limit(self, mode: AircraftCameraMode) -> str:
        """Report renderer availability for an aircraft camera.
        @param mode Requested viewpoint.
        @return Reason the mode is unavailable, or an empty string.
        """
        ...

    def begin_aircraft_camera(self, mode: AircraftCameraMode) -> None:
        """Borrow the navigation camera and activate the required renderer.
        @param mode Requested viewpoint.
        """
        ...

    def update_aircraft_camera(self, frame: AircraftCameraFrame) -> str:
        """Deliver the latest pose to the active renderer.
        @param frame Camera pose and attitude provenance in SI units.
        @return Renderer error, or an empty string.
        """
        ...

    def end_aircraft_camera(self) -> None:
        """Release the borrowed camera and restore the previous navigation view."""
        ...
