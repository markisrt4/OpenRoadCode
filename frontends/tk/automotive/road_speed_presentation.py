# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Convert mapped SI limits for the Home MPH presentation."""

import math

from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitState

MPS_PER_MPH = 0.44704


def speed_limit_display(
    state: RoadSpeedLimitState, speed_mph: float | None
) -> tuple[str, bool]:
    """Return a limit label and overspeed status without inventing missing data."""
    if state.limit_mps is None:
        return "—", False
    limit_mph = state.limit_mps / MPS_PER_MPH
    over = (
        speed_mph is not None
        and math.isfinite(speed_mph)
        and speed_mph * MPS_PER_MPH > state.limit_mps + 1e-9
    )
    return f"{limit_mph:.0f}", over
