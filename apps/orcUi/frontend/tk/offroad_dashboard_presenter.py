# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Present ORC navigation state on the reusable off-road dashboard."""

from __future__ import annotations

from apps.orcUi.navigation_presenter import AttitudePresentationState, PositionPresentationState
from frontends.tk.automotive import OffroadDashboardPanel
from ui.navigation import HeadingReference, PositionFix


def apply_offroad_dashboard_state(
    panel: OffroadDashboardPanel,
    *,
    position: PositionPresentationState,
    attitude: AttitudePresentationState,
) -> None:
    """! @brief Apply presentation-friendly navigation state to an off-road dashboard.
    @param panel ORC panel whose presentation is being composed or updated.
    @param position Latest geographic position fix in normalized SI coordinates.
    @param attitude Immutable orientation telemetry already prepared for display.
    """
    panel.set_heading(
        attitude.heading_rad,
        HeadingReference.RELATIVE,
    )
    panel.set_pitch(attitude.pitch_rad)
    panel.set_roll(attitude.roll_rad)

    if position.latitude_rad is None or position.longitude_rad is None:
        panel.set_position(None)
        return

    panel.set_position(
        PositionFix(
            latitude_rad=position.latitude_rad,
            longitude_rad=position.longitude_rad,
            altitude_m=position.altitude_m,
            pfom_m=position.accuracy_m,
        )
    )
