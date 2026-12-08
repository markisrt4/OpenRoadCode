# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Mapped limits use MPH without implying a limit where none is known."""

import pytest

from frontends.tk.automotive.road_speed_presentation import speed_limit_display
from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitState


@pytest.mark.parametrize(
    "limit,speed,text,over",
    [
        (None, 70, "—", False),
        (35 * 0.44704, 35, "35", False),
        (35 * 0.44704, 36, "35", True),
        (35 * 0.44704, None, "35", False),
        (35 * 0.44704, float("nan"), "35", False),
        (35 * 0.44704, float("inf"), "35", False),
        (72 / 3.6, 40, "45", False),
    ],
)
def test_limits_and_overspeed_use_consistent_units(limit, speed, text, over):
    assert speed_limit_display(RoadSpeedLimitState(limit), speed) == (text, over)
