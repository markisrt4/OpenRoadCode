# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Invalid road limits cannot enter the presentation contract."""

from dataclasses import FrozenInstanceError

import pytest

from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitState


@pytest.mark.parametrize("value", [0, -1, True, float("inf"), float("nan")])
def test_invalid_limit_cannot_enter_presentation(value: float) -> None:
    with pytest.raises(ValueError):
        RoadSpeedLimitState(value)


@pytest.mark.parametrize("attribute,value", [("limit_mps", 20), ("road_name", "Other")])
def test_limit_state_is_immutable(attribute: str, value: object) -> None:
    state = RoadSpeedLimitState(15)
    with pytest.raises(FrozenInstanceError):
        setattr(state, attribute, value)
