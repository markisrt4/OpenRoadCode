# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Home preserves only the latest road limit across widget lifetimes."""

from unittest.mock import Mock, patch

from apps.orcUi.frontend.tk.home_screen import HomeScreen
from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitState


def test_hidden_home_clears_old_limit_before_rebuilding():
    """! @brief Verify that hidden home clears old limit before rebuilding."""
    host = Mock()
    home = HomeScreen(
        host,
        map_runtime=Mock(),
        map_request_handler=Mock(),
        theme_bundle=Mock(),
        presentation=Mock(),
        telemetry_profile_request=None,
        on_expand_context=Mock(),
    )
    first, second = Mock(), Mock()
    first.selection.return_value = ("AUTOMOTIVE", {"AUTOMOTIVE": 0, "PERSONAL": 0})
    home.set_road_speed_limit(RoadSpeedLimitState(15))
    with patch(
        "apps.orcUi.frontend.tk.home_screen.build_home_screen",
        side_effect=[(Mock(), first), (Mock(), second)],
    ):
        home.show()
        first.set_road_speed_limit.assert_called_with(RoadSpeedLimitState(15))
        home.hide()
        first.reset_mock()
        home.set_road_speed_limit(RoadSpeedLimitState())
        first.set_road_speed_limit.assert_not_called()
        home.show()
        second.set_road_speed_limit.assert_called_with(RoadSpeedLimitState())


def test_limit_update_skips_destroyed_context():
    """! @brief Verify that limit update skips destroyed context."""
    home = HomeScreen.__new__(HomeScreen)
    home._context_rail = Mock()
    home._context_rail.winfo_exists.return_value = False

    home.set_road_speed_limit(RoadSpeedLimitState(15))

    home._context_rail.set_road_speed_limit.assert_not_called()
    assert home._road_speed_limit == RoadSpeedLimitState(15)
