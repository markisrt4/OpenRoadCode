# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Unit tests for settings host location."""

from unittest.mock import Mock, patch

from apps.orcUi.frontend.tk.settings_panel import SettingsPanel
from apps.orcUi.frontend.tk.settings_screen import SettingsScreen
from common.units import UnitSystem
from ui.navigation.host_location_ui_if import HostLocationState


def test_settings_binds_host_requests_and_drops_hidden_panel_updates():
    """! @brief Verify that settings binds host requests and drops hidden panel updates."""
    host, handler, panel = Mock(), Mock(), Mock()
    screen = SettingsScreen(
        host,
        theme_bundle=Mock(),
        telemetry_profile_request=None,
        vehicle_configuration=Mock(),
        on_vehicle_configuration_changed=Mock(),
        unit_system=lambda: UnitSystem.IMPERIAL,
        on_unit_system_changed=Mock(),
        on_back=Mock(),
    )
    screen.set_host_location_request_handler(handler)
    state = HostLocationState("Ready")
    screen.set_host_location_state(state)
    with patch(
        "apps.orcUi.frontend.tk.settings_screen.build_settings_screen", return_value=panel
    ) as build:
        screen.show()
    handler.show.assert_called_once()
    assert build.call_args.kwargs["host_location_handler"] is handler
    assert build.call_args.kwargs["host_location_state"] == state
    pending = HostLocationState("Checking", busy=True)
    screen.set_host_location_state(pending)
    panel.set_host_location_state.assert_called_once_with(pending)
    screen.hide()
    handler.hide.assert_called_once()
    panel.reset_mock()
    screen.set_host_location_state(HostLocationState("Late"))
    panel.set_host_location_state.assert_not_called()


def test_share_button_emits_only_the_semantic_request():
    """! @brief Verify that share button emits only the semantic request."""
    panel = object.__new__(SettingsPanel)
    panel._location_handler = Mock()
    panel._host_location_state = HostLocationState()
    panel._location_action()
    panel._location_handler.share_host_location.assert_called_once()


def test_share_control_hides_during_live_sharing_and_returns_when_it_expires():
    """! @brief Verify that share control hides during live sharing and returns when it expires."""
    panel = object.__new__(SettingsPanel)
    panel._location_handler = Mock()
    panel._location_status = Mock()
    panel._location_button = Mock()
    panel.set_host_location_state(HostLocationState(sharing=True))
    panel._location_button.grid_remove.assert_called_once_with()
    panel._location_button.grid.assert_not_called()
    panel.set_host_location_state(HostLocationState(sharing=False))
    panel._location_button.grid.assert_called_once_with()


def test_restart_button_emits_only_the_semantic_request():
    """! @brief Verify that restart button emits only the semantic request."""
    panel = object.__new__(SettingsPanel)
    panel._location_handler = Mock()
    panel._host_location_state = HostLocationState(can_restart=True)
    panel._location_action()
    panel._location_handler.restart_location_service.assert_called_once()


def test_repeated_resize_events_do_not_reconfigure_the_same_geometry():
    """! @brief Verify that repeated resize events do not reconfigure the same geometry."""
    label = Mock()
    label.cget.return_value = 200
    SettingsPanel._update_location_wrap(label, 200)
    label.configure.assert_not_called()
    SettingsPanel._update_location_wrap(label, 240)
    label.configure.assert_called_once_with(wraplength=240)
    label.cget.return_value = 240
    SettingsPanel._update_location_wrap(label, 240)
    label.configure.assert_called_once()
