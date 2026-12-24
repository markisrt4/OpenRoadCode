# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Presentation state for navigation telemetry in orcUi."""

from __future__ import annotations

from dataclasses import dataclass

from messaging.contracts.navigation import AttitudeStateData, PositionStateData


@dataclass(frozen=True, slots=True)
class PositionPresentationState:
    """Position values in SI units for ORC views."""

    latitude_rad: float | None = None
    longitude_rad: float | None = None
    altitude_m: float | None = None
    fix_mode: int | None = None
    satellites_visible: int | None = None
    satellites_used: int | None = None
    accuracy_m: float | None = None
    is_cached: bool = False


@dataclass(frozen=True, slots=True)
class AttitudePresentationState:
    """Vehicle orientation in radians for ORC views."""

    heading_rad: float | None = None
    pitch_rad: float | None = None
    roll_rad: float | None = None


class NavigationPresenter:
    """Project SI telemetry onto the fields consumed by ORC views."""

    @staticmethod
    def present_position(state: PositionStateData) -> PositionPresentationState:
        """! @brief Convert normalized geographic position and motion into UI display values.
        @param state Current PositionStateData snapshot.
        @return Coordinates in radians, altitude in metres, and fix accuracy in metres.
        """
        return PositionPresentationState(
            latitude_rad=state.latitude_rad,
            longitude_rad=state.longitude_rad,
            altitude_m=state.altitude_m,
            fix_mode=state.fix_mode,
            satellites_visible=state.satellites_visible,
            satellites_used=state.satellites_used,
            accuracy_m=state.accuracy_m,
            is_cached=state.is_cached,
        )

    @staticmethod
    def present_attitude(state: AttitudeStateData) -> AttitudePresentationState:
        """! @brief Retain normalized heading, pitch, and roll for display.
        @param state Current AttitudeStateData snapshot.
        @return Display heading, pitch, and roll in radians, preserving missing values.
        """
        return AttitudePresentationState(
            heading_rad=state.heading_rad,
            pitch_rad=state.pitch_rad,
            roll_rad=state.roll_rad,
        )
