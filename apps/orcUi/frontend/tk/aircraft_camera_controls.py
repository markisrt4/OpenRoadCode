# SPDX-License-Identifier: MIT
"""Touch controls for the tracked aircraft camera."""

import tkinter as tk
from collections.abc import Callable
from functools import partial

from ui.navigation.aircraft_camera_if import AircraftCameraMode, AircraftCameraState
from ui.theme import UiTheme
from ui.ui_widget import UiWidget


class AircraftCameraControls(tk.Frame, UiWidget):
    def __init__(
        self,
        parent: tk.Misc,
        theme: UiTheme,
        request: Callable[[AircraftCameraMode | None], None],
    ) -> None:
        super().__init__(parent, bg=theme.background)
        self._theme = theme
        self._buttons: dict[AircraftCameraMode | None, tk.Button] = {}
        for index, mode in enumerate((*AircraftCameraMode, None)):
            button = tk.Button(
                self,
                text=(
                    "Track"
                    if mode is AircraftCameraMode.OVERHEAD
                    else mode.value
                    if mode is not None
                    else "Exit camera"
                ),
                command=partial(self._request_mode, request, mode),
                relief=tk.FLAT,
                bg=theme.control_background,
                fg=theme.control_text,
                disabledforeground=theme.text_muted,
                activebackground=theme.control_active,
                highlightbackground=theme.border,
                highlightthickness=1,
                font=("Helvetica", -13, "bold"),
            )
            button.grid(row=index // 2, column=index % 2, sticky="ew", ipady=9, padx=2, pady=2)
            self.columnconfigure(index % 2, weight=1, uniform="camera")
            self._buttons[mode] = button
        self._status = tk.Label(
            self,
            bg=theme.background,
            fg=theme.text_muted,
            anchor="w",
            justify=tk.LEFT,
            font=("Helvetica", -12),
            wraplength=212,
        )
        self._status.grid(row=3, columnspan=2, sticky="ew", padx=3, pady=(3, 0))
        self.bind(
            "<Configure>",
            lambda event: self._status.configure(wraplength=max(120, event.width - 10)),
        )
        self.update_state(AircraftCameraState())

    def _request_mode(
        self,
        request: Callable[[AircraftCameraMode | None], None],
        mode: AircraftCameraMode | None,
    ) -> None:
        request(None if mode is AircraftCameraMode.OVERHEAD and mode is self._active_mode else mode)

    def update_state(self, state: AircraftCameraState) -> None:
        self._active_mode = state.mode
        reasons = {option.mode: option.reason for option in state.options}
        for mode, button in self._buttons.items():
            active = mode is not None and mode is state.mode
            enabled = state.mode is not None if mode is None else reasons.get(mode) == ""
            button.configure(
                state=tk.NORMAL if enabled or active else tk.DISABLED,
                bg=self._theme.control_active if active else self._theme.control_background,
                highlightbackground=self._theme.accent_primary if active else self._theme.border,
            )
        if state.mode is not None:
            instruction = (
                "Drag the view to look around."
                if state.mode is AircraftCameraMode.FREE_LOOK
                else ""
            )
            status = " · ".join(filter(None, (state.mode.value, state.status, instruction)))
        else:
            unique_reasons = dict.fromkeys(reason for reason in reasons.values() if reason)
            status = state.status or " · ".join(unique_reasons) or "Select an aircraft camera."
        self._status.configure(text=status)
