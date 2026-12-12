# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Off-road screen lifecycle for the integrated orcUi Tk frontend."""

from __future__ import annotations

from collections.abc import Callable

from apps.orcUi.frontend.tk.presentation_state import OrcUiPresentationState
from apps.orcUi.navigation_presenter import AttitudePresentationState, PositionPresentationState
from frontends.tk.automotive import OffroadDashboardPanel
from frontends.tk.tk_screen import TkScreen
from frontends.tk.tk_screen_host_if import TkScreenHostIf
from ui.navigation.navigation_request_handler_if import (
    NavigationCommandState,
    NavigationRequestHandlerIf,
)
from ui.screen_ui_if import ScreenId
from ui.theme import ThemeBundle

from .offroad_dashboard_presenter import apply_offroad_dashboard_state


class OffRoadScreen(TkScreen):
    """! @brief Own the standalone OFF-ROAD context destination."""

    SCREEN_ID = ScreenId("OFF-ROAD")

    def __init__(
        self,
        host: TkScreenHostIf,
        *,
        theme_bundle: Callable[[], ThemeBundle],
        presentation: OrcUiPresentationState,
        on_back: Callable[[], None],
        request_handler: NavigationRequestHandlerIf | None = None,
    ) -> None:
        """! @brief Bind the off-road screen to its shell and initial presentation.
        @param self Instance of OffRoadScreen.
        @param host Local service host or address.
        @param theme_bundle Current palette and theme assets.
        @param presentation Application presentation state or binding used by the composed view.
        @param on_back Callback invoked when the user requests back navigation.
        @param request_handler Semantic command handler for calibration and heading reset.
        """
        super().__init__(self.SCREEN_ID)
        self._host = host
        self._theme_bundle = theme_bundle
        self._presentation = presentation
        self._on_back = on_back
        self._request_handler = request_handler
        self._command_state: NavigationCommandState | None = None
        self._panel: OffroadDashboardPanel | None = None

    def show(self) -> None:
        """! @brief Build OFF-ROAD content from the latest navigation state.
        @param self Instance of OffRoadScreen.
        """
        self._host.activate_screen(self)
        self._host.clear_screen_content()
        self._host.set_screen_title("OFF-ROAD")
        self._host.set_screen_back_action(self._on_back)
        panel = OffroadDashboardPanel(
            self._host.screen_parent,
            pitch_warning_deg=30.0,
            roll_warning_deg=25.0,
            request_handler=self._request_handler,
        )
        panel.set_style_sheet(self._theme_bundle().style_sheet)
        panel.pack(fill="both", expand=True)
        self._panel = panel
        if self._command_state is not None:
            panel.set_command_state(self._command_state)
        self._apply_navigation_state()

    def hide(self) -> None:
        """! @brief Discard the current panel reference when the screen hides.
        @param self Instance of OffRoadScreen.
        """
        self._panel = None

    def apply_command_state(self, state: NavigationCommandState) -> None:
        """! @brief Retain command feedback and update the dashboard if mounted.
        @param self Instance of OffRoadScreen.
        @param state Latest progress, result and availability for the controls.
        """
        self._command_state = state
        panel = self._panel
        if panel is not None and panel.winfo_exists():
            panel.set_command_state(state)

    def apply_position_state(self, state: PositionPresentationState) -> None:
        """! @brief Repaint visible navigation instruments using the latest position.
        @param self Instance of OffRoadScreen.
        @param state Immutable position telemetry already prepared for display.
        """
        self._apply_navigation_state()

    def apply_attitude_state(self, state: AttitudePresentationState) -> None:
        """! @brief Repaint visible navigation instruments using the latest attitude.
        @param self Instance of OffRoadScreen.
        @param state Immutable orientation telemetry already prepared for display.
        """
        self._apply_navigation_state()

    def _apply_navigation_state(self) -> None:
        panel = self._panel
        if panel is None or not panel.winfo_exists():
            return
        apply_offroad_dashboard_state(
            panel,
            position=self._presentation.position,
            attitude=self._presentation.attitude,
        )
