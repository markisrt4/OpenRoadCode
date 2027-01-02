"""Semantic controls and SI presentation state for virtual flight."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable

from ui.navigation.map_ui_if import GeoPoint


class FlightView(StrEnum):
    COCKPIT = "cockpit"
    CHASE = "chase"
    FREE_LOOK = "free-look"


class FlightAction(StrEnum):
    START = "start"
    STOP = "stop"
    PAUSE = "pause"
    RESET = "reset"
    LEFT = "left"
    RIGHT = "right"
    CLIMB = "climb"
    DESCEND = "descend"
    FASTER = "faster"
    SLOWER = "slower"
    STRAIGHT = "straight"
    CAMERA = "camera"


@dataclass(frozen=True, slots=True)
class VirtualFlightFrame:
    position: GeoPoint
    course_rad: float = 0.0
    speed_m_s: float = 55.0
    climb_m_s: float = 0.0
    turn_rad_s: float = 0.0
    view: FlightView = FlightView.CHASE
    paused: bool = False


@runtime_checkable
class VirtualFlightControlIf(Protocol):
    @property
    def flight_frame(self) -> VirtualFlightFrame | None:
        """Return the current immutable flight state.

        @return Active flight snapshot, or None.
        """
        ...

    def request_flight(self, action: FlightAction) -> None:
        """Apply a flight command.

        @param action Virtual flight control to apply.
        """
        ...
