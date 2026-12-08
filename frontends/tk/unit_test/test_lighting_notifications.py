# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Lighting messages use the shell notification contract."""

from dataclasses import replace
from unittest.mock import Mock

from frontends.tk.lighting import LightingScreen
from ui.lighting import LightingState
from ui.notification_if import NotificationSeverity


def test_persistent_connection_error_only_notifies_once_until_recovery() -> None:
    sink = Mock()
    screen = LightingScreen(Mock(), theme={}, back_action=Mock(), notification_sink=sink)
    screen.lighting_panel = Mock()
    unavailable = LightingState(connection_error="Bluetooth support is unavailable")

    screen.set_lighting_state(unavailable)
    screen.set_lighting_state(replace(unavailable, status_message="Refreshed"))

    sink.publish.assert_called_once()
    notification = sink.publish.call_args.args[0]
    assert notification.code == "lighting.connection"
    assert notification.severity is NotificationSeverity.ERROR
    assert notification.message == "Bluetooth support is unavailable"

    screen.set_lighting_state(LightingState())
    screen.set_lighting_state(unavailable)
    assert sink.publish.call_count == 2


def test_request_error_notifies_without_a_connection_failure() -> None:
    sink = Mock()
    screen = LightingScreen(Mock(), theme={}, back_action=Mock(), notification_sink=sink)
    state = LightingState(error_message="Command failed")

    screen.set_lighting_state(state)
    sink.publish.assert_not_called()

    screen.lighting_panel = Mock()
    screen.set_lighting_state(state)
    assert sink.publish.call_args.args[0].code == "lighting.request"
