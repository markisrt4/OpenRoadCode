# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from pathlib import Path
from unittest.mock import Mock

from config.saved_destinations import SavedDestinationsConfig
from controllers.navigation.destination_setup_controller import DestinationSetupController
from controllers.navigation.saved_places_settings_controller import SavedPlacesSettingsController
from ui.navigation import GeoPoint
from ui.navigation.location_sharing_if import LocationSnapshot
from ui.navigation.saved_places_settings_if import SavedPlaceKey


def test_saved_places_use_the_existing_config_and_keep_both_slots(tmp_path: Path) -> None:
    config = SavedDestinationsConfig(tmp_path / "destinations.toml")
    setup = DestinationSetupController(config)
    choose = Mock()
    settings = SavedPlacesSettingsController(setup, choose, clock=lambda: 100.0)
    home, work = GeoPoint(0.7, -1.4), GeoPoint(0.8, -1.4)

    settings.update_location(LocationSnapshot(home, 90.0, source="gps", is_cached=True))
    settings.request_use_current_location(SavedPlaceKey.HOME)
    settings.update_location(LocationSnapshot(home, 89.0, source="gps"))
    settings.request_use_current_location(SavedPlaceKey.HOME)
    settings.update_location(LocationSnapshot(home, 100.0, source="simulation"))
    settings.request_use_current_location(SavedPlaceKey.HOME)
    assert config.load() == ()

    settings.update_location(LocationSnapshot(home, 99.0, source="gps"))
    settings.request_use_current_location(SavedPlaceKey.HOME)
    settings.request_choose_on_map(SavedPlaceKey.WORK)
    choose.assert_called_once_with(SavedPlaceKey.WORK)
    assert setup.current("work") is None
    assert settings.save_position(SavedPlaceKey.WORK, work)

    reopened = SavedPlacesSettingsController(setup, choose)
    assert reopened.state.home is not None and reopened.state.home.position == home
    assert reopened.state.work is not None and reopened.state.work.position == work


def test_invalid_map_center_does_not_replace_saved_destination(tmp_path: Path) -> None:
    setup = DestinationSetupController(SavedDestinationsConfig(tmp_path / "destinations.toml"))
    settings = SavedPlacesSettingsController(setup, Mock())
    assert settings.save_position(SavedPlaceKey.HOME, GeoPoint(0.7, -1.4))
    previous = setup.current("home")
    assert not settings.save_position(SavedPlaceKey.HOME, GeoPoint(2.0, -1.4))
    assert setup.current("home") == previous
