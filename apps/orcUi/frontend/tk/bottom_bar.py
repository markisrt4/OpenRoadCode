# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Persistent bottom controls for the integrated orcUi shell."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from apps.orcUi.performance_status import PerformanceStatus
from ui.radio import AircraftMenuRequestHandlerIf, AircraftMenuUiState
from ui.theme import ThemeBundle
from ui.ui_widget import UiWidget

from .gradient_control import GradientControl
from .shell_metrics import (
    BOTTOM_BAR_HEIGHT,
    FONT_CONTROL,
    FONT_STATUS,
)


def aircraft_button_text(*, enabled: bool, aircraft_count: int) -> str:
    """! @brief Format the compact persistent Aircraft menu status.
    @param enabled True to enable the named feature.
    @param aircraft_count Number of aircraft reported by the current tracking state.
    @return Visible Aircraft button label for the current tracking state.
    """
    del enabled, aircraft_count
    return "✈  AIRCRAFT ▾"


def aircraft_menu_labels(
    *, enabled: bool, aircraft_count: int, simulation: bool = False
) -> tuple[str, str, str]:
    """! @brief Describe Aircraft actions without coupling their behavior to Tk.
    @param enabled True to enable the named feature.
    @param aircraft_count Number of aircraft reported by the current tracking state.
    @param simulation Whether the source is a simulated acquisition.
    @return Labels for tracking, tracker navigation, and airband actions, in that order.
    """
    receiver = (
        "Simulated data · no live receiver"
        if simulation
        else ("Stop ADS-B receiver" if enabled else "Start ADS-B receiver")
    )
    count = max(0, aircraft_count)
    tracker = (
        "↗  Open simulated aircraft map"
        if simulation
        else ("↗  Open aircraft map" if enabled else "↗  Start tracking & open map")
    )
    if enabled and count:
        tracker += f" · {count} {'simulated' if simulation else 'nearby'}"
    return receiver, tracker, "♫  Open AM / pilot radio"


class OrcUiBottomBar(tk.Frame, UiWidget):
    """! @brief Own persistent volume, Aircraft, diagnostics, and theme controls."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        theme: ThemeBundle,
        volume_text: str,
        theme_label: str,
        on_volume_down: Callable[[], None],
        on_volume_up: Callable[[], None],
        on_theme_toggle: Callable[[], None],
        on_diagnostics: Callable[[], None],
    ) -> None:
        """! @brief Build the bottom-bar controls and bind semantic shell actions.
        @param self Instance of OrcUiBottomBar.
        @param parent Tk widget that owns the new child.
        @param theme Current UI theme used for rendering.
        @param volume_text Formatted volume label displayed in the shell.
        @param theme_label Label describing the appearance available from the theme toggle.
        @param on_volume_down Request a decrease in application audio volume.
        @param on_volume_up Request an increase in application audio volume.
        @param on_theme_toggle Request that the application switch between light and dark.
        @param on_diagnostics Open system diagnostics from the bottom bar.
        """
        ui = theme.ui
        super().__init__(parent, bg=ui.background, height=BOTTOM_BAR_HEIGHT)
        self._theme = theme
        self._adsb_enabled = False
        self._adsb_simulation = False
        self._aircraft_count = 0
        self._aircraft_handler: AircraftMenuRequestHandlerIf | None = None
        self._aircraft_popup: tk.Frame | None = None

        self.grid_propagate(False)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=0, minsize=120)
        for column in range(1, 4):
            self.grid_columnconfigure(column, weight=1, uniform="bottom-actions")

        volume = tk.Frame(
            self,
            bg=ui.surface,
            highlightthickness=0,
        )
        volume.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        volume.grid_rowconfigure(0, weight=1)
        volume.grid_columnconfigure(0, minsize=36)
        volume.grid_columnconfigure(1, weight=1)
        volume.grid_columnconfigure(2, minsize=36)
        down = self._button(on_volume_down, bold=True, parent=volume)
        down.configure(text="−")
        down.grid(row=0, column=0, sticky="nsew")
        self._volume_label = tk.Label(
            volume,
            text=volume_text,
            bg=ui.surface,
            fg=ui.text,
            font=("Sans", FONT_STATUS, "bold"),
        )
        self._volume_label.grid(row=0, column=1, sticky="nsew", pady=0)
        up = self._button(on_volume_up, bold=True, parent=volume)
        up.configure(text="+")
        up.grid(row=0, column=2, sticky="nsew")

        self._aircraft_button = self._button(self._show_aircraft_menu, bold=True)
        self._aircraft_button.grid(
            row=0,
            column=1,
            sticky="nsew",
            padx=0,
            pady=0,
        )
        theme_button = self._button(on_theme_toggle, bold=True)
        theme_button.configure(text=theme_label)
        self._performance_button = self._button(on_diagnostics, bold=True)
        self._performance_button.configure(cursor="hand2")
        self._performance_button.grid(row=0, column=2, sticky="nsew", padx=0, pady=0)
        self.set_performance_status(PerformanceStatus())
        theme_button.grid(row=0, column=3, sticky="nsew", padx=0, pady=0)
        self._paint_adsb()

    def _button(
        self,
        command: Callable[[], None],
        *,
        bold: bool,
        parent: tk.Misc | None = None,
    ) -> GradientControl:
        ui = self._theme.ui
        weight = "bold" if bold else "normal"
        return GradientControl(
            parent if parent is not None else self,
            command=command,
            bg=ui.control_background,
            fg=ui.control_text,
            activebackground=ui.control_active,
            activeforeground=ui.text,
            font=("Sans", FONT_CONTROL, weight),
        )

    def set_performance_status(self, status: PerformanceStatus) -> None:
        """! @brief Present observed computing-unit health alongside the shell controls.
        @param self Instance of OrcUiBottomBar.
        @param status Current status rendered for this feature.
        """
        self._performance_button.configure(
            text=status.text, fg=getattr(self._theme.ui, status.tone)
        )

    def set_volume_text(self, text: str) -> None:
        """! @brief Replace the visible volume label.
        @param self Instance of OrcUiBottomBar.
        @param text Text to display.
        """
        self._volume_label.configure(text=text)

    def set_aircraft_request_handler(self, handler: AircraftMenuRequestHandlerIf | None) -> None:
        """! @brief Bind the handler used by aircraft menu actions.
        @param self Instance of OrcUiBottomBar.
        @param handler Semantic request handler, or None where unbinding is supported.
        """
        self._aircraft_handler = handler

    def set_aircraft_state(self, state: AircraftMenuUiState) -> None:
        """! @brief Update aircraft menu presentation from the current tracking snapshot.
        @param self Instance of OrcUiBottomBar.
        @param state Current aircraft menu and ADS-B tracking presentation.
        """
        self._adsb_enabled = bool(state.adsb_enabled)
        self._adsb_simulation = state.simulation
        self._aircraft_count = max(0, int(state.aircraft_count))
        self._paint_adsb()

    def _toggle_adsb(self) -> None:
        handler = self._aircraft_handler
        if handler is None:
            return
        handler.request_adsb_enabled(not self._adsb_enabled)

    def _show_aircraft(self) -> None:
        if self._aircraft_handler is not None:
            self._aircraft_handler.request_open_tracker()

    def _show_aircraft_menu(self) -> None:
        if self._aircraft_popup is not None:
            self._close_aircraft_menu()
            return
        ui = self._theme.ui
        receiver, tracker, airband = aircraft_menu_labels(
            enabled=self._adsb_enabled,
            aircraft_count=self._aircraft_count,
            simulation=self._adsb_simulation,
        )
        root = self.winfo_toplevel()
        popup = tk.Frame(root, bg=ui.surface, bd=0, highlightthickness=0)
        self._aircraft_popup = popup
        tk.Label(
            popup,
            text="SIMULATED DATA"
            if self._adsb_simulation
            else ("RECEIVER ON" if self._adsb_enabled else "RECEIVER OFF · MAP STARTS TRACKING"),
            bg=ui.surface,
            fg=ui.text_muted,
            font=("Sans", 8, "bold"),
            anchor="w",
        ).pack(fill=tk.X, padx=12, pady=(8, 4))
        actions = [(tracker, self._show_aircraft)]
        if not self._adsb_simulation:
            actions.append((receiver, self._toggle_adsb))
        actions.append((airband, self._show_airband))
        for label, action in actions:
            tk.Button(
                popup,
                text=label,
                command=lambda selected=action: self._run_aircraft_action(selected),
                state=tk.NORMAL if self._aircraft_handler is not None else tk.DISABLED,
                bg=ui.control_background,
                fg=ui.text,
                activebackground=ui.control_active,
                activeforeground="#ffffff",
                relief=tk.FLAT,
                bd=0,
                highlightthickness=0,
                anchor="w",
                font=("Sans", FONT_CONTROL),
                padx=14,
                pady=9,
            ).pack(fill=tk.X, pady=(0, 2))
        self.update_idletasks()
        popup.update_idletasks()
        x = self._aircraft_button.winfo_rootx() - root.winfo_rootx()
        y = self._aircraft_button.winfo_rooty() - root.winfo_rooty() - popup.winfo_reqheight()
        popup.place(
            x=x, y=max(0, y), width=max(self._aircraft_button.winfo_width(), popup.winfo_reqwidth())
        )
        popup.lift()

    def _run_aircraft_action(self, action: Callable[[], None]) -> None:
        self._close_aircraft_menu()
        action()

    def _close_aircraft_menu(self) -> None:
        popup = self._aircraft_popup
        self._aircraft_popup = None
        if popup is not None:
            popup.destroy()

    def destroy(self) -> None:
        """! @brief Dismiss the aircraft menu before destroying the bottom bar.
        @param self Instance of OrcUiBottomBar.
        """
        self._close_aircraft_menu()
        super().destroy()

    def _show_airband(self) -> None:
        if self._aircraft_handler is not None:
            self._aircraft_handler.request_open_airband()

    def _paint_adsb(self) -> None:
        ui = self._theme.ui
        self._aircraft_button.configure(
            text=aircraft_button_text(
                enabled=self._adsb_enabled,
                aircraft_count=self._aircraft_count,
            ),
            state=tk.NORMAL,
            fg=ui.accent_success if self._adsb_enabled else ui.control_text,
        )
