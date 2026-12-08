# SPDX-License-Identifier: MIT
"""Regression coverage for aircraft presentation and selection decoding."""

from math import pi
from unittest.mock import Mock

import pytest

from controllers.adsb.aircraft_overlay_controller import (
    AircraftOverlayController,
    relative_position,
)
from protocols.map_renderer.map_aircraft_selection_source import decode_aircraft_selection
from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.navigation import GeoPoint


def test_selection_expiry() -> None:
    controller = AircraftOverlayController(Mock())
    details = Mock()
    controller.set_ui(details)
    controller.set_aircraft((AircraftPoint("ABC123"),))
    controller.request_aircraft_selection("abc123")
    assert details.set_aircraft_details_state.call_args.args[0].expanded
    controller.set_aircraft(())
    assert not details.set_aircraft_details_state.call_args.args[0].expanded
    assert controller.state.selected_icao is None


def test_relative_position() -> None:
    distance, bearing = relative_position(GeoPoint(0, 0), GeoPoint(0, pi / 180))
    assert distance == pytest.approx(111195, abs=2)
    assert bearing == pytest.approx(pi / 2)
    assert relative_position(None, GeoPoint(0, 0)) == (None, None)


@pytest.mark.parametrize("payload", [None, {}, {"icao": "invalid"}, {"icao": 123456}])
def test_invalid_selection(payload: object) -> None:
    assert decode_aircraft_selection(payload) is None


def test_valid_selection() -> None:
    assert decode_aircraft_selection({"icao": "abc123"}) == "ABC123"
