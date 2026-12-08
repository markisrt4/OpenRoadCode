# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Reusable Tk screen for lighting controls."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from frontends.tk import TkScreen, TkScreenHostIf
from frontends.tk.lighting.lighting_controls_panel import LightingControlsPanel
from ui.lighting import LightingRequestHandlerIf, LightingState, LightingUiIf
from ui.notification_if import Notification, NotificationSeverity, NotificationSinkIf
from ui.screen_ui_if import ScreenId


class LightingScreen(TkScreen, LightingUiIf):
    """Present lighting state and connect lighting request handling."""

    def __init__(
        self,
        host: TkScreenHostIf,
        *,
        theme: dict[str, Any],
        back_action: Callable[[], None],
        notification_sink: NotificationSinkIf | None = None,
    ) -> None:
        super().__init__(ScreenId("lighting"))
        self._host = host
        self._theme = theme
        self._back_action = back_action
        self._notification_sink = notification_sink
        self._shown_error: tuple[str, str] | None = None
        self._state: LightingState | None = None
        self._handler: LightingRequestHandlerIf | None = None
        self._activation_callback: Callable[[], None] | None = None
        self._deactivation_callback: Callable[[], None] | None = None
        self._destroy_callback: Callable[[], None] | None = None
        self._refresh_timer: str | None = None
        self.lighting_panel: LightingControlsPanel | None = None

    def set_lighting_state(self, state: LightingState | None) -> None:
        self._state = state
        if self.lighting_panel is not None:
            self.lighting_panel.set_lighting_state(state)
            self._notify_error(state)

    def _notify_error(self, state: LightingState | None) -> None:
        if state is None or self._notification_sink is None:
            return
        code = "lighting.connection" if state.connection_error else "lighting.request"
        message = state.connection_error or state.error_message
        if not message:
            self._shown_error = None
            return
        error = (code, message)
        if error == self._shown_error:
            return
        self._shown_error = error
        title = "Lighting connection" if state.connection_error else "Lighting request failed"
        self._notification_sink.publish(
            Notification(code, title, message, NotificationSeverity.ERROR, "lighting")
        )

    def set_lighting_request_handler(
        self,
        handler: LightingRequestHandlerIf | None,
    ) -> None:
        self._handler = handler
        if self.lighting_panel is not None:
            self.lighting_panel.set_lighting_request_handler(handler)

    def set_activation_callback(
        self,
        callback: Callable[[], None] | None,
    ) -> None:
        self._activation_callback = callback

    def set_lifecycle_callbacks(
        self,
        *,
        detach: Callable[[], None],
        close: Callable[[], None],
    ) -> None:
        """Bind cleanup callbacks supplied by the composition root."""
        self._deactivation_callback = detach
        self._destroy_callback = close

    def hide(self) -> None:
        panel = self.lighting_panel
        self.lighting_panel = None
        if panel is not None and self._refresh_timer is not None:
            panel.after_cancel(self._refresh_timer)
        self._refresh_timer = None
        if self._deactivation_callback is not None:
            self._deactivation_callback()
        if panel is not None:
            panel.set_lighting_request_handler(None)

    def close(self) -> None:
        """Remove presentation bindings before the Tk host is destroyed."""
        self.hide()
        if self._destroy_callback is not None:
            self._destroy_callback()
        self._activation_callback = None

    def _refresh(self) -> None:
        self._refresh_timer = None
        if self.lighting_panel is not None and self._handler is not None:
            self._handler.request_refresh()
            self._refresh_timer = self.lighting_panel.after(250, self._refresh)

    def show(self) -> None:
        self._host.activate_screen(self)
        self.hide()
        self._host.clear_screen_content()
        self._host.set_screen_title("Lighting Controls")
        self._host.set_screen_back_action(self._back_action)

        panel = LightingControlsPanel(
            parent=self._host.screen_parent,
            theme=self._theme,
        )
        panel.set_lighting_request_handler(self._handler)
        panel.set_lighting_state(self._state)
        panel.pack(fill="both", expand=True)
        self.lighting_panel = panel

        if self._activation_callback is not None:
            self._activation_callback()
        self._refresh()
        self._host.set_screen_status("Lighting controls ready")
