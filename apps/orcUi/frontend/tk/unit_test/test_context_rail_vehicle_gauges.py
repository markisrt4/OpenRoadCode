# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Headless tests for the Tk orcUi context-rail vehicle gauge binding."""

from unittest.mock import Mock

import pytest

from apps.orcUi.frontend.tk.context_rail import ContextRail
from apps.orcUi.theme_runtime import theme_bundle
from apps.orcUi.vehicle_presenter import VehiclePresentationState
from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitState
from ui.theme import ThemeMode


def _rail_with_gauges() -> ContextRail:
    rail = ContextRail.__new__(ContextRail)
    rail._vehicle_state = VehiclePresentationState()
    rail._vehicle_gauges = {
        "rpm": Mock(),
        "speed": Mock(),
        "boost": Mock(),
        "fuel": Mock(),
        "coolant": Mock(),
    }
    rail._gear_value_label = Mock()
    rail._speed_value_label = None
    rail._speed_limit_value_label = None
    rail._road_speed_limit = RoadSpeedLimitState()
    rail._boost_value_label = None
    return rail


def test_vehicle_values_feed_compact_home_gauges() -> None:
    """! @brief Verify that vehicle values feed compact home gauges."""
    rail = _rail_with_gauges()
    rail._vehicle_state = VehiclePresentationState(
        speed_mph=47.0,
        engine_speed_rpm=3250.0,
        boost_psi=11.7,
        fuel_percent=63.0,
        gear="3",
        coolant_temperature_f=194.0,
    )

    rail._paint_vehicle_values()

    rail._vehicle_gauges["rpm"].set_value.assert_called_once_with(3.25)
    rail._vehicle_gauges["speed"].set_value.assert_called_once_with(47.0)
    rail._vehicle_gauges["boost"].set_value.assert_called_once_with(11.7)
    rail._vehicle_gauges["fuel"].set_value.assert_called_once_with(63.0)
    rail._vehicle_gauges["coolant"].set_value.assert_called_once_with(194.0)
    rail._gear_value_label.configure.assert_called_once_with(text="3")


def test_missing_vehicle_values_leave_gauges_unset() -> None:
    """! @brief Verify that missing vehicle values leave gauges unset."""
    rail = _rail_with_gauges()

    rail._paint_vehicle_values()

    for gauge in rail._vehicle_gauges.values():
        gauge.set_value.assert_called_once_with(None)

    rail._gear_value_label.configure.assert_called_once_with(text="—")


@pytest.mark.parametrize(
    "speed,expected",
    [(47.4, "47"), (0.0, "0"), (-2.0, "0"), (None, "—"), (float("nan"), "—")],
)
def test_digital_speed_handles_missing_and_invalid_telemetry(speed, expected) -> None:
    """! @brief Verify that digital speed handles missing and invalid telemetry.
    @param speed Simulated vehicle speed.
    @param expected Expected result for this parametrized input.
    """
    rail = _rail_with_gauges()
    rail._speed_value_label = Mock()
    rail._vehicle_state = VehiclePresentationState(speed_mph=speed)

    rail._paint_vehicle_values()

    rail._speed_value_label.configure.assert_called_once_with(text=expected)


@pytest.mark.parametrize(
    "boost,text,color",
    [
        (11.7, "11.7", "accent_success"),
        (18.0, "18.0", "accent_warning"),
        (22.0, "22.0", "accent_danger"),
        (None, "—", "accent_success"),
        (float("inf"), "—", "accent_success"),
    ],
)
def test_digital_boost_keeps_threshold_colors(boost, text, color) -> None:
    """! @brief Verify that digital boost keeps threshold colors.
    @param boost Simulated engine boost value.
    @param text Expected rendered text.
    @param color Expected rendered color.
    """
    rail = _rail_with_gauges()
    rail._theme = theme_bundle(ThemeMode.DARK)
    rail._boost_value_label = Mock()
    rail._vehicle_state = VehiclePresentationState(boost_psi=boost)

    rail._paint_vehicle_values()

    rail._boost_value_label.configure.assert_called_once_with(
        text=text, fg=getattr(rail._theme.ui, color)
    )


def test_unknown_limit_clears_overspeed_highlight():
    """! @brief Verify that unknown limit clears overspeed highlight."""
    rail = _rail_with_gauges()
    rail._theme = theme_bundle(ThemeMode.DARK)
    rail._speed_value_label = Mock()
    rail._speed_limit_value_label = Mock()
    rail._vehicle_state = VehiclePresentationState(speed_mph=40)
    rail._road_speed_limit = RoadSpeedLimitState(35 * 0.44704)

    rail._paint_vehicle_values()

    rail._speed_limit_value_label.configure.assert_called_with(
        text="35", fg=rail._theme.ui.accent_warning
    )
    rail._speed_value_label.configure.assert_called_with(fg=rail._theme.ui.accent_warning)

    rail._road_speed_limit = RoadSpeedLimitState()
    rail._paint_vehicle_values()

    rail._speed_limit_value_label.configure.assert_called_with(text="—", fg=rail._theme.ui.text)
    rail._speed_value_label.configure.assert_called_with(fg=rail._theme.ui.text)
