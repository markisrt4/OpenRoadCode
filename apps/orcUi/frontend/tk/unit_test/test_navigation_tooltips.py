# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Verify camera help coverage and lifecycle at the frontend boundary."""

from unittest.mock import Mock, call, patch

import pytest

from apps.orcUi.frontend.tk.navigation_panel import NavigationPanel
from apps.orcUi.frontend.tk.navigation_panel_layout import build_navigation_panel
from apps.orcUi.frontend.tk.navigation_screen import NavigationScreen


def test_right_side_controls_have_action_descriptions():
    """! @brief Verify that right side controls have action descriptions."""
    panel = Mock()
    panel._map_platform = None
    panel._waze_handler = None
    panel._experience_handler = None
    with patch("apps.orcUi.frontend.tk.navigation_panel_layout.tk") as toolkit:
        toolkit.Frame.return_value.winfo_rgb.return_value = (65535, 65535, 65535)
        build_navigation_panel(panel)
    descriptions = [call.args[1] for call in panel._add_tooltip.call_args_list]
    assert len(descriptions) >= 13
    for text in (
        "Toggle following the vehicle",
        "Zoom in",
        "Zoom out",
        "Current map zoom level",
        "Switch between overhead 2D and tilted 3D view",
        "Rotate north to the top (turns follow off)",
        "Center on the vehicle and enable following",
    ):
        assert text in descriptions
    for direction in ("up", "down", "left", "right"):
        assert f"Pan the map {direction} on screen (turns follow off)" in descriptions
    assert any("Increase map tilt" in text for text in descriptions)
    assert any("Decrease map tilt" in text for text in descriptions)


def test_panel_cleanup_closes_all_tooltip_sessions_once():
    """! @brief Verify that panel cleanup closes all tooltip sessions once."""
    panel = object.__new__(NavigationPanel)
    first, second = Mock(), Mock()
    panel._tooltips = [first, second]
    panel.close_tooltips()
    panel.close_tooltips()
    first.close.assert_called_once()
    second.close.assert_called_once()
    assert panel._tooltips == []


def test_theme_rebuild_closes_tooltips_before_destroying_controls():
    """! @brief Verify that theme rebuild closes tooltips before destroying controls."""
    panel = object.__new__(NavigationPanel)
    lifecycle = Mock()
    panel._tooltips = [lifecycle.tooltip]
    panel.close_radar_menu = Mock()
    panel.configure = Mock()
    panel.winfo_children = Mock(return_value=[lifecycle.control])
    panel._build = Mock()
    panel.set_theme_bundle(Mock())
    assert lifecycle.mock_calls == [
        call.tooltip.close(),
        call.control.destroy(),
    ]


@pytest.mark.parametrize("method", ["hide", "close"])
def test_navigation_screen_closes_tooltips_when_unmounted(method):
    """! @brief Verify that navigation screen closes tooltips when unmounted.
    @param method Navigation lifecycle method to call before flushing queued work.
    """
    screen = object.__new__(NavigationScreen)
    panel = Mock()
    panel._map_platform = None
    panel._waze_handler = None
    panel._experience_handler = None
    screen._panel = panel
    screen._map_platform = None
    screen._radar_handler = None
    screen._route_weather = None
    screen._close_places_session = Mock()
    screen._map_runtime = Mock()
    getattr(screen, method)()
    panel.close_tooltips.assert_called_once()
    assert screen._panel is None


def test_camera_controls_start_as_compact_collapsible_drawer():
    """! @brief Verify that camera controls start as compact collapsible drawer."""
    frames = []

    def frame(*args, **kwargs):
        widget = Mock()
        widget.winfo_rgb.return_value = (65535, 65535, 65535)
        frames.append((widget, args, kwargs))
        return widget

    label = Mock()
    label.return_value.winfo_reqheight.return_value = 18
    with patch.multiple(
        "apps.orcUi.frontend.tk.navigation_panel_layout.tk",
        Frame=frame,
        Button=Mock(),
        Label=label,
        Canvas=Mock(),
        Scrollbar=Mock(),
        Menubutton=Mock(),
        Menu=Mock(),
        PhotoImage=Mock(),
        Toplevel=Mock(),
    ):
        panel = Mock()
        panel._map_platform = None
        panel._waze_handler = None
        panel._experience_handler = None
        build_navigation_panel(panel)
    controls = next(widget for widget, _args, kwargs in frames if kwargs.get("width") == 224)
    rail = panel._map_controls_rail
    assert controls.pack_propagate.call_args.args == (False,)
    assert not rail.place.called
