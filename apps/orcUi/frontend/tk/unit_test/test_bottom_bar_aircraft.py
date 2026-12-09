# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Aircraft menu presentation behavior without requiring a Tk display."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from apps.orcUi.frontend.tk.bottom_bar import (
    OrcUiBottomBar,
    aircraft_button_text,
    aircraft_menu_labels,
)
from ui.radio import AircraftMenuUiState


class BottomBarAircraftTest(unittest.TestCase):
    """! @brief Exercise bottom bar aircraft with isolated dependencies."""

    def test_simulated_feed_is_not_presented_as_a_real_receiver(self):
        """! @brief Verify that simulated feed is not presented as a real receiver.
        @param self Instance of BottomBarAircraftTest.
        """
        receiver, tracker, _ = aircraft_menu_labels(
            enabled=False, aircraft_count=0, simulation=True
        )
        self.assertEqual(receiver, "Simulated data · no live receiver")
        self.assertEqual(tracker, "↗  Open simulated aircraft map")

    def test_enabled_status_shows_aircraft_count(self) -> None:
        """! @brief Verify that enabled status shows aircraft count.
        @param self Instance of BottomBarAircraftTest.
        """
        self.assertEqual("✈  AIRCRAFT ▾", aircraft_button_text(enabled=True, aircraft_count=7))

    def test_disabled_status_and_menu_are_explicit(self) -> None:
        """! @brief Verify that disabled status and menu are explicit.
        @param self Instance of BottomBarAircraftTest.
        """
        self.assertEqual("✈  AIRCRAFT ▾", aircraft_button_text(enabled=False, aircraft_count=9))
        receiver, tracker, airband = aircraft_menu_labels(enabled=False, aircraft_count=9)
        self.assertEqual("Start ADS-B receiver", receiver)
        self.assertEqual("↗  Start tracking & open map", tracker)
        self.assertEqual("♫  Open AM / pilot radio", airband)

    def test_toggle_emits_nonblocking_semantic_request(self) -> None:
        """! @brief Verify that toggle emits nonblocking semantic request.
        @param self Instance of BottomBarAircraftTest.
        """
        handler = Mock()
        panel = SimpleNamespace(
            _aircraft_handler=handler,
            _adsb_enabled=False,
            _aircraft_count=3,
        )

        OrcUiBottomBar._toggle_adsb(panel)

        handler.request_adsb_enabled.assert_called_once_with(True)

    def test_aircraft_state_normalizes_count(self) -> None:
        """! @brief Verify that aircraft state normalizes count.
        @param self Instance of BottomBarAircraftTest.
        """
        self.assertEqual(0, AircraftMenuUiState(True, -2).aircraft_count)

    def test_nonzero_active_count_is_available_inside_menu(self) -> None:
        """! @brief Verify that nonzero active count is available inside menu.
        @param self Instance of BottomBarAircraftTest.
        """
        _receiver, tracker, _airband = aircraft_menu_labels(enabled=True, aircraft_count=7)
        self.assertEqual("↗  Open aircraft map · 7 nearby", tracker)

    def test_expanded_aircraft_button_collapses_existing_popup(self) -> None:
        """! @brief Verify that expanded aircraft button collapses existing popup.
        @param self Instance of BottomBarAircraftTest.
        """
        panel = SimpleNamespace(_aircraft_popup=Mock(), _close_aircraft_menu=Mock())

        OrcUiBottomBar._show_aircraft_menu(panel)

        panel._close_aircraft_menu.assert_called_once_with()

    def test_aircraft_action_closes_popup_before_dispatch(self) -> None:
        """! @brief Verify that aircraft action closes popup before dispatch.
        @param self Instance of BottomBarAircraftTest.
        """
        events = []
        panel = SimpleNamespace(_close_aircraft_menu=lambda: events.append("close"))

        OrcUiBottomBar._run_aircraft_action(panel, lambda: events.append("action"))

        self.assertEqual(["close", "action"], events)


if __name__ == "__main__":
    unittest.main()
