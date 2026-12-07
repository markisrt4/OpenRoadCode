# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""Provider turn codes become stable visual hints without parsing road text."""

import pytest
from navigationforge.route_planning import RouteTurn

from controllers.route_planning.valhalla_route_planning_controller import (
    ValhallaRoutePlanningController,
)


@pytest.mark.parametrize(
    "code,turn",
    [
        (15, RouteTurn.LEFT),
        (10, RouteTurn.RIGHT),
        (8, RouteTurn.STRAIGHT),
        (13, RouteTurn.U_TURN),
        (26, RouteTurn.ROUNDABOUT),
        (4, RouteTurn.ARRIVE),
        (None, RouteTurn.UNKNOWN),
        (999, RouteTurn.UNKNOWN),
        (True, RouteTurn.UNKNOWN),
    ],
)
def test_typed_direction_is_provider_data_not_instruction_guessing(
    code: int | None, turn: RouteTurn
) -> None:
    result = ValhallaRoutePlanningController._parse_maneuver(
        {
            "type": code,
            "instruction": "Continue onto Left Street",
            "street_names": ["", "Left Street"],
        }
    )
    assert result is not None
    assert result.turn == turn
    assert result.road_name == "Left Street"


def test_multileg_route_converts_units_and_rebases_maneuver_indexes() -> None:
    route = ValhallaRoutePlanningController._parse_route(
        {
            "trip": {
                "summary": {"length": 2.0, "time": 90.0},
                "legs": [
                    {"shape": "???A"},
                    {
                        "shape": "?A?A",
                        "maneuvers": [
                            {
                                "instruction": "Continue",
                                "length": 0.5,
                                "time": 20.0,
                                "begin_shape_index": 0,
                                "end_shape_index": 1,
                            }
                        ],
                    },
                ],
            }
        }
    )
    assert route.distance_m == pytest.approx(3218.688)
    assert route.duration_s == 90.0
    assert len(route.shape) == 3
    assert route.maneuvers[0].distance_m == pytest.approx(804.672)
    assert route.maneuvers[0].begin_shape_index == 1
    assert route.maneuvers[0].end_shape_index == 2
