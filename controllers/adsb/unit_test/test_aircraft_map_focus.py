# SPDX-License-Identifier: MIT
"""Aircraft map focus and category regression coverage."""

from math import pi
from unittest.mock import Mock

import pytest

from controllers.adsb.aircraft_map_focus import focus_aircraft
from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.adsb.emitter_category import emitter_label
from ui.navigation.map_ui_if import GeoPoint


def test_empty_focus() -> None:
    handler = Mock()
    assert not focus_aircraft(handler, (AircraftPoint("ABC123"),))
    assert not handler.mock_calls


def test_dateline_focus() -> None:
    handler = Mock()
    points = (
        AircraftPoint("ABC123", GeoPoint(0, 179 * pi / 180)),
        AircraftPoint("ABC124", GeoPoint(0, -179 * pi / 180)),
    )
    assert focus_aircraft(handler, points)
    handler.request_follow.assert_called_once_with(False)
    center = handler.request_center_on.call_args.args[0]
    assert abs(center.longitude_rad) == pytest.approx(pi)
    assert handler.request_zoom.call_args.args[0] > 5


def test_single_focus() -> None:
    handler = Mock()
    assert focus_aircraft(handler, (AircraftPoint("ABC123", GeoPoint(0, 0)),))
    handler.request_zoom.assert_called_once_with(12.0)


@pytest.mark.parametrize(
    ("tc", "category", "label"),
    [
        (4, 1, "Light aircraft"),
        (4, 7, "Rotorcraft"),
        (3, 1, "Glider"),
        (None, None, "Unknown aircraft"),
    ],
)
def test_emitter_labels(tc: int | None, category: int | None, label: str) -> None:
    assert emitter_label(tc, category) == label
