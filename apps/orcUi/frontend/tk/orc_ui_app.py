# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Integrated OpenRoadCode automotive application shell."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from apps.orcUi.display_connection import create_display_root, destroy_display_root
from apps.orcUi.navigation_presenter import PositionPresentationState
from apps.orcUi.notification_dispatcher import NotificationDispatcher
from apps.orcUi.orc_theme import toggle
from apps.orcUi.performance_status import PerformanceStatus
from apps.orcUi.theme_runtime import theme_bundle
from common.resource_cleanup import ResourceCleanup
from frontends.common.ui_callback_queue import UiCallbackQueue
from ui.notification_if import Notification, NotificationSeverity
from ui.radio import AircraftMenuRequestHandlerIf, AircraftMenuUiState
from ui.screen_ui_if import ScreenUiIf
from ui.system import SystemLifecycleRequestHandlerIf, VolumeRequestHandlerIf, VolumeUiIf
from ui.system.online_mode_if import OnlineModeIf
from ui.system_diagnostics import SystemDiagnosticsSnapshot
from ui.theme import ThemeMode
from ui.ui_action import UiAction
from ui.ui_widget import UiWidget
from ui.weather import WeatherAlertUiEvent

from .error_dialog import ErrorDialog
from .performance_overlay import PerformanceOverlay
from .power_dialog import PowerDialog
from .screen_builders import build_placeholder
from .shell_construction import build_shell, format_volume, toggle_shell_theme
from .shell_lifecycle import configure_window, restore_window_decorations, run_shell, shutdown_shell
from .shell_navigation import (
    activate_shell_screen,
    add_navigation_destination,
    deactivate_shell_screen,
    navigate_shell,
    register_shell_screen,
    set_shell_title,
)
from .shell_view import OrcUiShellView
from .software_update_dialog import SoftwareUpdateDialog
from .ui_callback_mixin import UiCallbackMixin


class OrcUiApp(UiCallbackMixin, VolumeUiIf, UiWidget):
    """! @brief Own the Tk shell, active screen lifecycle, and UI-thread callbacks."""

    def __init__(
        self,
        *,
        lifecycle_handler: SystemLifecycleRequestHandlerIf,
        online_mode: OnlineModeIf | None = None,
        application_name: str = "OpenRoadCode",
    ) -> None:
        """! @brief Create the Tk root, chrome, dialogs, and UI callback queue. @param self Shell.
        @param lifecycle_handler Receives restart and power-off requests.
        @param online_mode Optional source of the active online policy.
        @param application_name Base window title.
        """
        self._lifecycle_handler = lifecycle_handler
        self._application_name = application_name
        self._theme_mode = ThemeMode.DARK
        self._theme = theme_bundle(self._theme_mode)
        ui = self._theme.ui
        self._closing = False
        self._callback_queue = UiCallbackQueue()
        self._ui_callbacks: set[str] = set()
        self._active_screen: ScreenUiIf | None = None
        self._shell: OrcUiShellView | None = None
        self._power_dialog: PowerDialog | None = None
        self._root = create_display_root()
        self._performance_overlay = PerformanceOverlay(self._root)
        self._error_dialog = ErrorDialog(self._root, lambda: self._theme)
        self._software_update_dialog = SoftwareUpdateDialog(self._root, lambda: self._theme)
        self.notification_sink = NotificationDispatcher(
            self.dispatch_ui,
            self._present_notification,
        )
        self._root.bind_all("<Control-Shift-P>", self._toggle_performance_overlay)
        with ResourceCleanup() as cleanup:
            cleanup.callback(self.shutdown)
            self._root.title(self._application_name)
            self._borderless: bool
            configure_window(self)
            self._root.configure(bg=ui.background)
            self._adsb_enabled = False
            self._adsb_simulation = False
            self._aircraft_handler: AircraftMenuRequestHandlerIf | None = None
            self._aircraft_count = 0
            self._active_nav = ""
            self._diagnostics_return = "HOME"
            self._initial_destination: str | None = None
            self._nav_items: list[str] = []
            self._screen_registry: dict[str, ScreenUiIf] = {}
            self._screen_navigation_labels: dict[str, str]
            self._content: tk.Frame
            self._volume_percent: float | None = None
            self._volume_muted: bool | None = None
            self._volume_request_handler: VolumeRequestHandlerIf | None = None
            self._theme_change_handler: Callable[[ThemeMode], None] | None = None
            self._settings_action: Callable[[], None] | None = None
            self._power_dialog = PowerDialog(
                self._root,
                theme=lambda: self._theme,
                on_exit=self._on_close,
                on_restart=self._restart_ui,
                on_shutdown=self._shutdown_system,
            )
            self.online_mode = online_mode
            self._connectivity_toggle: Callable[[], None] | None = None
            self._internet_status: bool | None = None
            self._build_shell()
            self.schedule_ui_callback(16, self._drain_ui_callbacks)
            cleanup.release()

    def set_connectivity_handler(self, handler: Callable[[], None]) -> None:
        """! @brief Bind the shell's online-mode toggle. @param self Shell.
        @param handler Semantic toggle callback.
        """
        self._connectivity_toggle = handler

    def _toggle_online_mode(self) -> None:
        if self._connectivity_toggle is not None:
            self._connectivity_toggle()

    def set_online_status(self, online: bool, reachable: bool | None) -> None:
        """! @brief Paint connectivity and update the weather online policy. @param self Shell.
        @param online Effective online policy.
        @param reachable Internet reachability, or None while unknown.
        """
        self._internet_status = reachable
        if self._shell is not None:
            self._shell.set_online_status(online, reachable)
            self._shell.set_weather_online(online)

    @property
    def theme_mode(self) -> ThemeMode:
        """! @brief Expose the active shell theme. @param self Shell.
        @return Current light or dark mode.
        """
        return self._theme_mode

    @property
    def screen_parent(self) -> tk.Misc:
        """! @brief Expose the screen container. @param self Shell.
        @return Tk host that owns the active screen widgets.
        """
        return self._content

    def set_theme_change_handler(self, handler: Callable[[ThemeMode], None] | None) -> None:
        """! @brief Connect theme changes to composition-owned consumers. @param self Shell.
        @param handler Receiver of the new mode, or None to clear it.
        """
        self._theme_change_handler = handler

    def set_settings_action(self, action: Callable[[], None]) -> None:
        """! @brief Connect the settings control to composition-owned navigation. @param self Shell.
        @param action Callback invoked when settings is requested.
        """
        self._settings_action = action

    def bind_bluetooth_settings(self, action: Callable[[], None]) -> Callable[[bool], None]:
        """! @brief Connect the Bluetooth settings action. @param self Shell.
        @param action Callback invoked by the Bluetooth control.
        @return Callback accepting Bluetooth connection updates.
        @exception RuntimeError If the shell has not been built.
        """
        if self._shell is None:
            raise RuntimeError("Shell must be built before binding Bluetooth settings")
        self._shell.bind_bluetooth_settings(action)
        return self._shell.set_bluetooth_connected

    def set_volume_request_handler(self, handler: VolumeRequestHandlerIf | None) -> None:
        """! @brief Connect shell volume controls to semantic requests. @param self Shell.
        @param handler Volume request receiver, or None to clear it.
        """
        self._volume_request_handler = handler

    def set_volume(self, volume_percent: float | None) -> None:
        """! @brief Display normalized system volume. @param self Shell.
        @param volume_percent Percent clamped to 0–100, or None when unknown.
        """
        self._volume_percent = (
            None if volume_percent is None else max(0.0, min(100.0, volume_percent))
        )
        self._paint_volume()

    def set_muted(self, muted: bool | None) -> None:
        """! @brief Display system mute state. @param self Shell.
        @param muted Mute state, or None when unknown.
        """
        self._volume_muted = muted
        self._paint_volume()

    def set_initial_destination(self, label: str) -> None:
        """! @brief Select the composition-owned startup destination. @param self Shell.
        @param label Destination name, stripped and uppercased.
        @exception ValueError If the normalized label is empty.
        """
        destination = label.strip().upper()
        if not destination:
            raise ValueError("Initial destination must not be empty")
        self._initial_destination = destination

    def register_navigation_destination(self, label: str, *, before: str | None = None) -> None:
        """! @brief Add a sidebar destination independently of screen registration.
        @param self Shell. @param label Nonempty destination label, stripped and uppercased.
        @param before Existing sidebar label before which to insert.
        @exception ValueError If the normalized label is empty.
        """
        add_navigation_destination(self, label, before)

    def register_navigation_action(self, label: str, action: Callable[[], None]) -> None:
        """! @brief Bind an action to a normalized sidebar label. @param self Shell.
        @param label Sidebar label, stripped and uppercased.
        @param action Callback used in place of standard screen navigation.
        """
        if not hasattr(self, "_navigation_actions"):
            self._navigation_actions = {}
        self._navigation_actions[label.strip().upper()] = action

    def _navigate_from_sidebar(self, label: str) -> None:
        action = getattr(self, "_navigation_actions", {}).get(label)
        if action is not None:
            action()
        else:
            self.navigate_to(label)

    def register_screen(
        self,
        label: str,
        screen: ScreenUiIf,
        *,
        before: str | None = None,
        show_in_navigation: bool = True,
        navigation_label: str | None = None,
    ) -> None:
        """! @brief Register a screen and optionally add it to the sidebar. @param self Shell.
        @param label Nonempty destination name, stripped and uppercased.
        @param screen Screen with show and hide lifecycle methods.
        @param before Existing sidebar label before which to insert.
        @param show_in_navigation Whether to add a sidebar entry.
        @param navigation_label Optional sidebar label separate from the screen key.
        @exception ValueError If the normalized screen label is empty.
        """
        register_shell_screen(self, label, screen, before, show_in_navigation, navigation_label)

    def navigate_to(self, name: str) -> None:
        """! @brief Show a registered screen or a placeholder and reset prior screen chrome.
        @param self Shell. @param name Destination, stripped and uppercased.
        @exception ValueError If the normalized destination is empty.
        """
        navigate_shell(self, name)

    def close_diagnostics(self) -> None:
        """! @brief Return to the destination that opened Diagnostics. @param self Shell."""
        self.navigate_to(self._diagnostics_return)

    def _toggle_performance_overlay(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        self._performance_overlay.set_visible(not self._performance_overlay.visible)

    def update_performance_overlay(self, snapshot: SystemDiagnosticsSnapshot) -> None:
        """! @brief Forward diagnostics to the performance overlay. @param self Shell.
        @param snapshot Latest system diagnostics measurements.
        """
        self._performance_overlay.update(snapshot)

    def performance_overlay_enabled(self) -> bool:
        """! @brief Read the overlay state. @param self Shell.
        @return True when the performance overlay is visible.
        """
        return bool(self._performance_overlay.visible)

    def set_performance_overlay_enabled(self, enabled: bool) -> None:
        """! @brief Set performance overlay visibility. @param self Shell.
        @param enabled Whether to show the overlay.
        """
        self._performance_overlay.set_visible(enabled)

    def toggle_performance_overlay(self) -> None:
        """! @brief Invert performance overlay visibility. @param self Shell."""
        self._toggle_performance_overlay()

    def set_performance_status(self, status: PerformanceStatus) -> None:
        """! @brief Present computing-unit health in persistent chrome. @param self Shell.
        @param status Latest aggregated performance state.
        """
        if self._shell is not None:
            self._shell.set_performance_status(status)

    def set_position_state(self, state: PositionPresentationState) -> None:
        """! @brief Present vehicle-position availability in persistent chrome. @param self Shell.
        @param state Live, cached, or unavailable position state.
        """
        if self._shell is not None:
            self._shell.set_position_state(state)

    def activate_screen(self, screen: ScreenUiIf) -> None:
        """! @brief Hide the previous screen and clear its back action. @param self Shell.
        @param screen Screen to make active. Re-selecting it has no effect.
        """
        activate_shell_screen(self, screen)

    def clear_screen_content(self) -> None:
        """! @brief Destroy the widgets in the shared screen container. @param self Shell."""
        self._clear_content()

    def set_screen_title(self, title: str) -> None:
        """! @brief Update the window title and mounted breadcrumb. @param self Shell.
        @param title Screen title, or empty to use the application title.
        """
        set_shell_title(self, title)

    def set_screen_back_action(self, action: Callable[[], None]) -> None:
        """! @brief Show the active screen's back action in persistent chrome. @param self Shell.
        @param action Semantic callback for navigating back.
        """
        if self._shell is not None:
            self._shell.set_back_action(action)

    def _present_notification(self, notification: Notification) -> None:
        """Present on Tk's UI thread; never paint in an embedded viewport."""
        info = notification.severity is NotificationSeverity.INFO
        self._error_dialog.show(notification.title, notification.message, informational=info)

    def show_error(self, title: str, message: str) -> None:
        """! @brief Present an error outside the embedded viewport. @param self Shell.
        @param title Dialog title. @param message Dialog body.
        """
        self._error_dialog.show(title, message)

    def offer_software_update(self, revision: str, on_accept: Callable[[], None]) -> None:
        """! @brief Present a checkout update for user approval. @param self Shell.
        @param revision Available ORC revision.
        @param on_accept Callback invoked when the user approves.
        """
        self._software_update_dialog.show(revision, on_accept)

    def set_screen_status(self, message: str) -> None:
        """! @brief Forward status text to mounted chrome. @param self Shell.
        @param message New status line, or empty to clear.
        """
        if self._shell is not None:
            self._shell.set_status(message)

    def run(self, *, on_ui_ready: Callable[[], None] | None = None) -> None:
        """! @brief Run Tk on the main thread and restore the prior SIGINT handler at shutdown.
        @param self Shell. @param on_ui_ready Optional idle callback after initial navigation.
        @exception RuntimeError If a startup destination has not been configured.
        """
        run_shell(self, on_ui_ready)

    def _restore_window_decorations(self, _event: object | None = None) -> None:
        """Leave borderless mode without closing the ORC process."""
        restore_window_decorations(self)

    def _on_sigint(self, _signum: int, _frame: object) -> None:
        self._root.after_idle(self._shutdown)

    def _shutdown(self) -> None:
        self.shutdown()

    def shutdown(self) -> None:
        """! @brief Reject queued work and attempt all frontend cleanup once on its thread.
        @param self Shell.
        """
        shutdown_shell(self)

    def _destroy_root(self) -> None:
        destroy_display_root(self._root)

    def handle_screen_action(self, action: UiAction) -> None:
        """! @brief Forward an action to the active screen while the shell is open.
        @param self Shell. @param action Semantic UI action.
        """
        if not self._closing and self._active_screen is not None:
            self._active_screen.handle_ui_action(action)

    def _build_shell(self) -> None:
        build_shell(self, OrcUiShellView)

    def set_weather_status(self, text: str) -> None:
        """! @brief Display the current weather summary in persistent chrome. @param self Shell.
        @param text Formatted summary from the weather presentation layer.
        """
        if self._shell is not None:
            self._shell.set_weather_status(text)

    def present_weather_alert(self, alert: WeatherAlertUiEvent | None) -> None:
        """! @brief Forward weather alert state to persistent chrome. @param self Shell.
        @param alert Alert to show, or None to clear it.
        """
        if self._shell is not None:
            self._shell.show_weather_alert(alert)

    def set_breadcrumb(self, *parts: str) -> None:
        """! @brief Forward breadcrumb segments to mounted chrome. @param self Shell.
        @param parts Destination and optional nested labels.
        """
        if self._shell is not None:
            self._shell.set_breadcrumb(*parts)

    def _rebuild_side_nav(self) -> None:
        if self._shell is not None:
            self._shell.rebuild_navigation()

    def set_aircraft_request_handler(self, handler: AircraftMenuRequestHandlerIf | None) -> None:
        """! @brief Retain the aircraft handler and bind it to mounted chrome. @param self Shell.
        @param handler Aircraft-menu request receiver, or None to clear it.
        """
        self._aircraft_handler = handler
        if self._shell is not None:
            self._shell.set_aircraft_request_handler(handler)

    def set_adsb_state(
        self, *, enabled: bool, aircraft_count: int = 0, simulation: bool = False
    ) -> None:
        """! @brief Retain ADS-B state and forward it to mounted chrome. @param self Shell.
        @param enabled Whether the receiver is enabled.
        @param aircraft_count Tracked aircraft count, clamped to zero or greater.
        @param simulation Whether the displayed traffic is simulated.
        """
        self._adsb_enabled = bool(enabled)
        self._adsb_simulation = simulation
        self._aircraft_count = max(0, int(aircraft_count))
        if self._shell is not None:
            self._shell.set_aircraft_state(
                AircraftMenuUiState(
                    self._adsb_enabled,
                    self._aircraft_count,
                    self._adsb_simulation,
                )
            )

    def _rebuild_shell_theme(self) -> None:
        if self._shell is not None:
            self._shell.rebuild(theme=self._theme, theme_mode=self._theme_mode)
            if self.online_mode is not None:
                self.set_online_status(self.online_mode.online, self._internet_status)

    def _open_settings(self) -> None:
        action = self._settings_action
        if action is not None:
            action()

    def _request_volume_up(self) -> None:
        handler = self._volume_request_handler
        if handler is not None:
            handler.request_volume_up()

    def _request_volume_down(self) -> None:
        handler = self._volume_request_handler
        if handler is not None:
            handler.request_volume_down()

    def _volume_text(self) -> str:
        return format_volume(self._volume_percent, self._volume_muted)

    def _paint_volume(self) -> None:
        if self._shell is not None:
            self._shell.set_volume_text(self._volume_text())

    def _restart_ui(self) -> None:
        self._lifecycle_handler.request_restart_ui()
        self._shutdown()

    def show_power_dialog(self) -> None:
        """! @brief Open the power dialog if the shell is ready and still open. @param self Shell."""
        if not self._closing and self._power_dialog is not None:
            self._power_dialog.show()

    def _shutdown_system(self) -> None:
        self._lifecycle_handler.request_poweroff()
        self._shutdown()

    def _toggle_theme(self) -> None:
        toggle_shell_theme(self, toggle, theme_bundle)

    def _deactivate_active_screen(self) -> None:
        deactivate_shell_screen(self)

    def _paint_nav(self) -> None:
        if self._shell is not None:
            labels = getattr(self, "_screen_navigation_labels", {})
            self._shell.set_active_navigation(labels.get(self._active_nav, self._active_nav))

    def _clear_content(self) -> None:
        for child in self._content.winfo_children():
            child.destroy()

    def _on_close(self) -> None:
        self._shutdown()

    def _show_placeholder(self, name: str) -> None:
        self._clear_content()
        build_placeholder(self._content, name, theme=self._theme)
