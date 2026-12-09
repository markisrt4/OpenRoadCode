# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Persistent chrome ownership for the integrated orcUi Tk shell."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import datetime

from apps.orcUi.navigation_presenter import PositionPresentationState
from apps.orcUi.orc_theme import toggle_label
from apps.orcUi.performance_status import PerformanceStatus
from ui.radio import AircraftMenuRequestHandlerIf, AircraftMenuUiState
from ui.theme import ThemeBundle, ThemeMode
from ui.ui_widget import UiWidget
from ui.weather import WeatherAlertUiEvent

from .bluetooth_button import BluetoothButton
from .bottom_bar import OrcUiBottomBar
from .shell_chrome import build_footer, build_settings_button, build_top_bar
from .shell_metrics import SHELL_PAD_X, SHELL_PAD_Y
from .side_nav import OrcUiSideNav
from .weather_alert_banner import WeatherAlertBanner, show_weather_alert_details


class OrcUiShellView(UiWidget):
    """! @brief Own persistent chrome and preserve the central screen host across theme changes."""

    def __init__(
        self,
        root: tk.Tk,
        *,
        theme: ThemeBundle,
        theme_mode: ThemeMode,
        nav_items: list[str],
        active_nav: str,
        on_navigate: Callable[[str], None],
        on_power: Callable[[], None],
        on_theme_toggle: Callable[[], None],
        on_settings: Callable[[], None],
        on_volume_down: Callable[[], None],
        on_volume_up: Callable[[], None],
        volume_text: str,
        on_online_toggle: Callable[[], None] = lambda: None,
    ) -> None:
        """! @brief Build chrome, create the content host, and start the shell clock.
        @param self View.
        @param root Caller-owned Tk root.
        @param theme Theme colors and styles used to build chrome.
        @param theme_mode Current light or dark mode.
        @param nav_items Shared ordered list of sidebar destination labels.
        @param active_nav Initially active sidebar label.
        @param on_navigate Receives the selected destination label.
        @param on_power Opens the power dialog.
        @param on_theme_toggle Requests a theme change.
        @param on_settings Opens settings.
        @param on_volume_down Requests a decrease in volume.
        @param on_volume_up Requests an increase in volume.
        @param volume_text Initial formatted volume readout.
        @param on_online_toggle Requests a change to effective online policy.
        """
        self._root = root
        self._theme = theme
        self._theme_mode = theme_mode
        self._nav_items = nav_items
        self._active_nav = active_nav
        self._on_navigate = on_navigate
        self._on_power = on_power
        self._on_online_toggle = on_online_toggle
        self._online = True
        self._internet_reachable: bool | None = None
        self._on_theme_toggle = on_theme_toggle
        self._on_settings = on_settings
        self._on_volume_down = on_volume_down
        self._on_volume_up = on_volume_up
        self._volume_text = volume_text
        self._adsb_enabled = False
        self._adsb_simulation = False
        self._aircraft_count = 0
        self._aircraft_handler: AircraftMenuRequestHandlerIf | None = None
        self._side_nav: OrcUiSideNav | None = None
        self._bottom_bar: OrcUiBottomBar | None = None
        self._clock_label: tk.Label | None = None
        self._weather_status_label: tk.Label | None = None
        self._position_status_label: tk.Label | None = None
        self._bluetooth_button: BluetoothButton | None = None
        self._bluetooth_action: Callable[[], None] | None = None
        self._bluetooth_connected = False
        self._position_state = PositionPresentationState()
        self._weather_status_text = "☁  --°"
        self._back_action: Callable[[], None] | None = None
        self._back_button: tk.Button | None = None
        self._breadcrumb_label: tk.Label | None = None
        self._status_label: tk.Label | None = None
        self._status_text = ""
        self._performance_status = PerformanceStatus()
        self._breadcrumb = active_nav
        self._clock_after_id: str | None = None
        self._weather_alert: WeatherAlertUiEvent | None = None
        self._weather_alert_banner: WeatherAlertBanner | None = None
        self._weather_alert_after_id: str | None = None

        root.grid_rowconfigure(1, weight=1)
        root.grid_columnconfigure(1, weight=1)
        self.content = tk.Frame(root, bg=theme.ui.background)
        self.content.grid(
            row=1,
            column=1,
            sticky="nsew",
            padx=(SHELL_PAD_Y, SHELL_PAD_X),
            pady=SHELL_PAD_Y,
        )
        self._build_chrome()
        self._update_clock()

    def set_online_status(self, online: bool, reachable: bool | None) -> None:
        """! @brief Paint the connectivity summary in persistent chrome.
        @param self View.
        @param online Effective online policy.
        @param reachable Internet reachability, or None while unknown.
        """
        self._online = online
        self._internet_reachable = reachable
        ui = self._theme.ui
        if not online:
            text, color = ("OFFLINE · NO NET" if reachable is False else "OFFLINE"), ui.text_muted
        elif reachable is True:
            text, color = "ONLINE", ui.accent_success
        elif reachable is False:
            text, color = "ONLINE · NO NET", ui.accent_danger
        else:
            text, color = "ONLINE · CHECKING", ui.text_muted
        self._online_button.set_status(text, color, online and reachable is True)

    def set_position_state(self, state: PositionPresentationState) -> None:
        """! @brief Present live, estimated, or unavailable vehicle-position status.
        @param self View.
        @param state Position fix mode, coordinates, and cache provenance.
        """
        self._position_state = state
        label = self._position_status_label
        if label is None or not label.winfo_exists():
            return
        has_fix = (
            state.fix_mode is not None
            and state.fix_mode >= 2
            and state.latitude_deg is not None
            and state.longitude_deg is not None
        )
        if state.is_cached and has_fix:
            text, color = "GPS EST   ◌🚗", self._theme.ui.accent_warning
        elif has_fix:
            text, color = "GPS LIVE   🚗", self._theme.ui.text
        else:
            text, color = "GPS --   ◌", self._theme.ui.text_muted
        label.configure(text=text, fg=color)

    def rebuild(self, *, theme: ThemeBundle, theme_mode: ThemeMode) -> None:
        """! @brief Recreate themed chrome and redisplay any active alert around the same content
            host.
        @param self View.
        @param theme Replacement theme colors and styles.
        @param theme_mode New light or dark mode.
        """
        self._theme = theme
        self._theme_mode = theme_mode
        for child in self._root.winfo_children():
            if child is self.content:
                continue
            child.destroy()
        self._root.configure(bg=theme.ui.background)
        self.content.configure(bg=theme.ui.background)
        self._build_chrome()
        if self._weather_alert is not None:
            self.show_weather_alert(self._weather_alert)

    def rebuild_navigation(self) -> None:
        """! @brief Refresh mounted sidebar controls from retained destinations.
        @param self View.
        """
        if self._side_nav is not None and self._side_nav.winfo_exists():
            self._side_nav.rebuild(
                theme=self._theme,
                items=self._nav_items,
                active=self._active_nav,
            )

    def set_active_navigation(self, name: str) -> None:
        """! @brief Change the active destination, breadcrumb, and sidebar highlight.
        @param self View.
        @param name Active destination label.
        """
        self._active_nav = name
        self.set_breadcrumb(name)
        if self._side_nav is not None and self._side_nav.winfo_exists():
            self._side_nav.set_active(active=name, theme=self._theme)

    def set_back_action(self, action: Callable[[], None] | None) -> None:
        """! @brief Show the current screen's back action when present.
        @param self View.
        @param action Callback to invoke, or None to hide the control.
        """
        self._back_action = action
        if self._back_button is not None:
            if action is None:
                self._back_button.grid_remove()
            else:
                self._back_button.grid(row=0, column=2, padx=10, pady=2)

    def _request_back(self) -> None:
        action = self._back_action
        if action is not None:
            action()

    def set_breadcrumb(self, *parts: str) -> None:
        """! @brief Uppercase, strip, and deduplicate adjacent breadcrumb segments.
        @param self View.
        @param parts Labels ordered from destination to leaf. Empty input uses the active
            destination.
        """
        normalized = [part.strip().upper() for part in parts if part and part.strip()]
        deduplicated = [
            part
            for index, part in enumerate(normalized)
            if index == 0 or part != normalized[index - 1]
        ]
        self._breadcrumb = "  ›  ".join(deduplicated) if deduplicated else self._active_nav
        if self._breadcrumb_label is not None and self._breadcrumb_label.winfo_exists():
            self._breadcrumb_label.configure(text=self._breadcrumb)

    def close(self) -> None:
        """! @brief Cancel the weather timer and clock callback during Tk teardown.
        @param self View.
        """
        self._cancel_weather_alert_timer()
        if self._clock_after_id is not None:
            try:
                self._root.after_cancel(self._clock_after_id)
            except tk.TclError:
                pass
            self._clock_after_id = None

    def set_weather_online(self, online: bool) -> None:
        """! @brief Retain the weather policy and update the live alert banner.
        @param self View.
        @param online Whether online weather operations are enabled.
        """
        self._weather_online = online
        if self._weather_alert_banner is not None:
            self._weather_alert_banner.set_online(online)

    def show_weather_alert(self, alert: WeatherAlertUiEvent | None) -> None:
        """! @brief Show, replace, or clear the persistent shell weather alert.
        @param self View.
        @param alert Alert to display, or None to dismiss it.
        """
        if alert is None:
            self.dismiss_weather_alert()
            return
        self._weather_alert = alert
        banner = self._weather_alert_banner
        if banner is None or not banner.winfo_exists():
            banner = WeatherAlertBanner(
                self._root,
                theme=self._theme,
                on_details=self._show_weather_alert_details,
                on_dismiss=self.dismiss_weather_alert,
            )
            self._weather_alert_banner = banner
        banner.set_online(getattr(self, "_weather_online", True))
        banner.set_alert(alert)  # type: ignore[no-untyped-call]
        banner.place(relx=0.5, y=52, anchor="n", relwidth=0.78)
        banner.lift()
        self._schedule_weather_alert_tick()

    def dismiss_weather_alert(self) -> None:
        """! @brief Cancel expiry updates and hide the current weather alert. @param self View."""
        self._cancel_weather_alert_timer()
        self._weather_alert = None
        banner = self._weather_alert_banner
        if banner is not None and banner.winfo_exists():
            banner.place_forget()

    def _schedule_weather_alert_tick(self) -> None:
        self._cancel_weather_alert_timer()
        alert = self._weather_alert
        if alert is None:
            return
        now = datetime.now().astimezone()
        if alert.expires_at is not None and alert.expires_at <= now:
            self.dismiss_weather_alert()
            return
        banner = self._weather_alert_banner
        if banner is not None and banner.winfo_exists():
            banner.update_expiration(now)
        self._weather_alert_after_id = self._root.after(1000, self._schedule_weather_alert_tick)

    def _cancel_weather_alert_timer(self) -> None:
        if self._weather_alert_after_id is None:
            return
        try:
            self._root.after_cancel(self._weather_alert_after_id)
        except tk.TclError:
            pass
        self._weather_alert_after_id = None

    def _show_weather_alert_details(self) -> None:
        alert = self._weather_alert
        if alert is None:
            return
        show_weather_alert_details(
            self._root, alert, theme=self._theme, online=getattr(self, "_weather_online", True)
        )

    def set_weather_status(self, text: str) -> None:
        """! @brief Retain weather summary text and paint it when the label is mounted.
        @param self View.
        @param text Formatted weather summary.
        """
        self._weather_status_text = text
        if self._weather_status_label is not None and self._weather_status_label.winfo_exists():
            self._weather_status_label.configure(text=text)

    def set_performance_status(self, status: PerformanceStatus) -> None:
        """! @brief Retain observed health across screen changes and theme rebuilds.
        @param self View.
        @param status Latest computing-unit health state.
        """
        self._performance_status = status
        if self._bottom_bar is not None and self._bottom_bar.winfo_exists():
            self._bottom_bar.set_performance_status(status)

    def set_status(self, text: str) -> None:
        """! @brief Retain status text across theme rebuilds.
        @param self View.
        @param text Status line to display, or empty to clear.
        """
        self._status_text = text
        if self._status_label is not None and self._status_label.winfo_exists():
            self._status_label.configure(text=text)

    def set_volume_text(self, text: str) -> None:
        """! @brief Retain volume text and paint it in the mounted bottom bar.
        @param self View.
        @param text Formatted volume and mute readout.
        """
        self._volume_text = text
        if self._bottom_bar is not None and self._bottom_bar.winfo_exists():
            self._bottom_bar.set_volume_text(text)

    def set_aircraft_request_handler(self, handler: AircraftMenuRequestHandlerIf | None) -> None:
        """! @brief Retain and forward the aircraft-menu request handler.
        @param self View.
        @param handler Request receiver, or None to clear it.
        """
        self._aircraft_handler = handler
        if self._bottom_bar is not None and self._bottom_bar.winfo_exists():
            self._bottom_bar.set_aircraft_request_handler(handler)

    def set_aircraft_state(self, state: AircraftMenuUiState) -> None:
        """! @brief Retain ADS-B state and update the mounted bottom bar.
        @param self View.
        @param state Receiver enablement, tracked aircraft count, and simulation flag.
        """
        self._adsb_enabled = bool(state.adsb_enabled)
        self._adsb_simulation = state.simulation
        self._aircraft_count = max(0, int(state.aircraft_count))
        if self._bottom_bar is not None and self._bottom_bar.winfo_exists():
            self._bottom_bar.set_aircraft_state(state)

    def _update_clock(self) -> None:
        if not self._root.winfo_exists():
            return
        text = datetime.now().strftime("%I:%M %p     %a, %b %d").lstrip("0")
        if self._clock_label is not None and self._clock_label.winfo_exists():
            self._clock_label.configure(text=text)
        self._clock_after_id = self._root.after(1000, self._update_clock)

    def bind_bluetooth_settings(self, action: Callable[[], None] | None) -> None:
        """! @brief Bind the settings action and refresh the mounted Bluetooth control.
        @param self View.
        @param action Settings callback, or None to clear it.
        """
        self._bluetooth_action = action
        if self._bluetooth_button is not None:
            self._bluetooth_button.set_action(action)

    def set_bluetooth_connected(self, connected: bool) -> None:
        """! @brief Update the themed Bluetooth icon color.
        @param self View.
        @param connected Whether a Bluetooth connection is active.
        """
        self._bluetooth_connected = connected
        if self._bluetooth_button is not None:
            blue = "#60a5fa" if self._theme_mode is ThemeMode.DARK else "#1d4ed8"
            self._bluetooth_button.set_color(blue if connected else self._theme.ui.text_muted)

    def _build_chrome(self) -> None:
        self._weather_alert_banner = None
        (
            self._clock_label,
            self._weather_status_label,
            self._position_status_label,
            self._bluetooth_button,
            self._online_button,
        ) = build_top_bar(
            self._root,
            theme=self._theme,
            on_power=self._on_power,
            on_online_toggle=self._on_online_toggle,
        )
        self.set_online_status(self._online, self._internet_reachable)
        self.set_position_state(self._position_state)
        self.bind_bluetooth_settings(self._bluetooth_action)
        self.set_bluetooth_connected(self._bluetooth_connected)
        self._weather_status_label.configure(text=self._weather_status_text)
        self._side_nav = OrcUiSideNav(
            self._root,
            theme=self._theme,
            items=self._nav_items,
            active=self._active_nav,
            on_navigate=self._on_navigate,
        )
        self._side_nav.grid(
            row=1,
            rowspan=2,
            column=0,
            sticky="ns",
            padx=(SHELL_PAD_X, 0),
            pady=SHELL_PAD_Y,
        )
        self._side_nav.grid_propagate(False)

        self._bottom_bar = OrcUiBottomBar(
            self._root,
            theme=self._theme,
            volume_text=self._volume_text,
            theme_label=toggle_label(self._theme_mode),
            on_volume_down=self._on_volume_down,
            on_volume_up=self._on_volume_up,
            on_theme_toggle=self._on_theme_toggle,
            on_diagnostics=lambda: self._on_navigate("DIAGNOSTICS"),
        )
        self._bottom_bar.grid(
            row=2,
            column=1,
            sticky="ew",
            padx=(SHELL_PAD_X, SHELL_PAD_X + 78),
        )
        self._bottom_bar.set_aircraft_request_handler(self._aircraft_handler)
        self._bottom_bar.set_aircraft_state(
            AircraftMenuUiState(
                self._adsb_enabled,
                self._aircraft_count,
                self._adsb_simulation,
            )
        )
        self._breadcrumb_label, self._status_label = build_footer(self._root, theme=self._theme)
        self._settings_button = build_settings_button(
            self._root, current_theme=lambda: self._theme, on_settings=lambda: self._on_settings()
        )
        ui = self._theme.ui
        self._back_button = tk.Button(
            self._breadcrumb_label.master,
            text="‹ BACK",
            command=self._request_back,
            bg=ui.control_background,
            fg=ui.control_text,
            activebackground=ui.control_active,
            activeforeground=ui.text,
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
        )
        self.set_back_action(self._back_action)
        self.set_performance_status(self._performance_status)
        self._breadcrumb_label.configure(text=self._breadcrumb)
        self._status_label.configure(text=self._status_text)
