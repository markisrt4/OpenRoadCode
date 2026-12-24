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


def test_follow_tracks_new_positions_and_stops_on_close_or_switch() -> None:
    from dataclasses import replace

    camera = Mock()
    details = Mock()
    controller = AircraftOverlayController(Mock(), camera=camera)
    controller.set_ui(details)
    first = AircraftPoint("ABC123", position=GeoPoint(0, 0))
    second = AircraftPoint("ABC456", position=GeoPoint(0, 0.2))
    controller.set_aircraft((first, second))
    controller.request_aircraft_selection(first.icao)
    controller.request_selected_aircraft_follow(True)
    camera.request_center_on.assert_called_once_with(first.position)
    assert details.set_aircraft_details_state.call_args.args[0].following

    controller.set_aircraft((first, second))
    moved = replace(first, position=GeoPoint(0, 0.1))
    controller.set_aircraft((moved, second))
    assert camera.request_center_on.call_count == 2
    camera.request_center_on.assert_called_with(moved.position)
    stale = replace(moved, position=GeoPoint(0, 0.15), stale=True)
    controller.set_aircraft((stale, second))
    assert camera.request_center_on.call_count == 2
    assert details.set_aircraft_details_state.call_args.args[0].stale

    controller.request_aircraft_selection(second.icao)
    assert not details.set_aircraft_details_state.call_args.args[0].following
    controller.request_selected_aircraft_follow(True)
    camera.request_center_on.assert_called_with(second.position)
    controller.request_aircraft_details_expanded(False)
    assert controller.state.selected_icao is None
    assert controller.state.follow_icao is None


def test_trail_toggle_retains_history_until_selection_changes() -> None:
    from dataclasses import replace

    from frontends.common.map_aircraft_overlay_ui import MapAircraftOverlayUi

    renderer = Mock()
    details = Mock()
    controller = AircraftOverlayController(MapAircraftOverlayUi(renderer))
    controller.set_ui(details)
    first = AircraftPoint("ABC123", position=GeoPoint(0, 0))
    second = AircraftPoint("ABC456", position=GeoPoint(0, 0.2))
    controller.set_aircraft((first, second))
    controller.request_aircraft_selection(first.icao)
    controller.request_selected_aircraft_trail(False)
    assert not details.set_aircraft_details_state.call_args.args[0].trail_visible
    controller.set_aircraft((replace(first, position=GeoPoint(0, 0.1)), second))
    renderer_features = renderer.set_aircraft.call_args.args[0]["features"]
    assert [item["id"] for item in renderer_features] == [first.icao, second.icao]

    controller.request_selected_aircraft_trail(True)
    renderer_features = renderer.set_aircraft.call_args.args[0]["features"]
    assert renderer_features[0]["id"] == "selected-aircraft-trail"
    assert renderer_features[1]["properties"]["selected"] is True
    controller.request_aircraft_selection(second.icao)
    renderer_features = renderer.set_aircraft.call_args.args[0]["features"]
    assert [item["id"] for item in renderer_features] == [first.icao, second.icao]
    assert renderer_features[1]["properties"]["selected"] is True
