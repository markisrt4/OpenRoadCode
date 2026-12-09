# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Regression coverage for feature-owned Home radio presentation."""

from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from apps.orcUi.composition.radio import configure_radio
from ui.theme import ThemeMode


class HomeRadioCompositionTest(unittest.TestCase):
    """! @brief Exercise home radio composition with isolated dependencies."""

    @patch("apps.orcUi.composition.radio.StreamingRadioNowPlaying")
    @patch("apps.orcUi.composition.radio.RadioScreen")
    @patch("apps.orcUi.composition.radio.StreamingRadioFavorites")
    @patch("apps.orcUi.composition.radio.RadioBrowserDirectory")
    def test_home_factory_uses_runtime_and_retained_screen(
        self, directory_type, favorites_type, screen_type, now_playing_type
    ):
        """! @brief Verify that home factory uses runtime and retained screen.
        @param self Instance of HomeRadioCompositionTest.
        @param directory_type Patched directory dependency supplied by the test.
        @param favorites_type Patched favorites dependency supplied by the test.
        @param screen_type Patched screen dependency supplied by the test.
        @param now_playing_type Patched now playing dependency supplied by the test.
        """
        app = Mock()
        app.theme_mode = ThemeMode.DARK
        runtime = Mock()
        composition = configure_radio(app, runtime)
        self.assertIs(composition.screen, screen_type.return_value)
        self.assertIs(composition.directory, directory_type.return_value)
        self.assertIs(composition.favorites, favorites_type.return_value)
        app.register_screen.assert_called_once_with("RADIO", composition.screen)
        parent = Mock()
        widget = composition.home_factory(parent)
        self.assertIs(widget, now_playing_type.return_value)
        kwargs = now_playing_type.call_args.kwargs
        self.assertIs(kwargs["state_source"], runtime.streaming_radio)
        kwargs["on_open_rf"]()
        app.navigate_to.assert_called_with("RADIO")
        composition.screen.open_rf.assert_called_once_with()
        kwargs["on_open_streaming"]()
        composition.screen.open_streaming.assert_called_once_with()
        kwargs["on_open_adsb"]()
        composition.screen.open_adsb.assert_not_called()
        composition.close()
        aircraft_handler = app.set_aircraft_request_handler.call_args.args[0]
        aircraft_handler.request_open_airband()
        app.navigate_to.assert_called_with("RADIO")
        composition.screen.open_airband.assert_called_once_with()

    @patch("apps.orcUi.composition.radio.StreamingRadioNowPlaying")
    @patch("apps.orcUi.composition.radio.RadioScreen")
    @patch("apps.orcUi.composition.radio.StreamingRadioFavorites")
    @patch("apps.orcUi.composition.radio.RadioBrowserDirectory")
    def test_home_factory_stays_in_composition(
        self, _directory_type, _favorites_type, _screen_type, _now_playing_type
    ):
        """! @brief Verify that home factory stays in composition.
        @param self Instance of HomeRadioCompositionTest.
        @param _directory_type Patched directory dependency supplied by the test.
        @param _favorites_type Patched favorites dependency supplied by the test.
        @param _screen_type Patched screen dependency supplied by the test.
        @param _now_playing_type Patched now playing dependency supplied by the test.
        """
        app = Mock()
        app.theme_mode = ThemeMode.DARK
        configure_radio(app, Mock())
        app.set_home_radio_factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
