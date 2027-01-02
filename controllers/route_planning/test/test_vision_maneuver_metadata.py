# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""Provider turn codes become stable visual hints without parsing road text."""

from math import radians
from unittest.mock import Mock

import pytest
from navigationforge.route_planning import GeoPoint, RouteRequest, RouteTurn, TravelMode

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
    client = Mock()
    client.route.return_value = {
        "trip": {
            "summary": {"length": 2, "time": 60},
            "legs": [
                {"shape": "??AA"},
                {
                    "shape": "AAAA",
                    "maneuvers": [
                        {
                            "type": code,
                            "instruction": "Continue onto Left Street",
                            "street_names": ["", "Left Street"],
                            "length": 0.25,
                            "time": 10,
                            "begin_shape_index": 0,
                            "end_shape_index": 1,
                        }
                    ],
                },
            ],
        }
    }
    planner = ValhallaRoutePlanningController(client)
    client.status.assert_called_once_with()
    assert planner.is_available

    route = planner.calculate_route(
        RouteRequest(
            GeoPoint.from_degrees(42, -83), GeoPoint.from_degrees(43, -84), TravelMode.BICYCLE
        )
    )

    payload = client.route.call_args.args[0]
    assert payload["costing"] == "bicycle"
    assert payload["units"] == "miles"
    assert payload["locations"][0]["lat"] == pytest.approx(42)
    assert payload["locations"][0]["lon"] == pytest.approx(-83)
    assert route.distance_m == pytest.approx(2 * 1609.344)
    assert route.duration_s == 60
    assert len(route.shape) == 3
    assert route.shape[-1].latitude_rad == pytest.approx(radians(0.000002))
    assert route.shape[-1].longitude_rad == pytest.approx(radians(0.000002))
    assert route.operation_id

    (maneuver,) = route.maneuvers
    assert maneuver.turn == turn
    assert maneuver.road_name == "Left Street"
    assert maneuver.distance_m == pytest.approx(0.25 * 1609.344)
    assert maneuver.duration_s == 10
    assert (maneuver.begin_shape_index, maneuver.end_shape_index) == (1, 2)
