# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Settings page for persistent Home and Work shortcuts."""

import math
import tkinter as tk

from ui import UiWidget
from ui.navigation.saved_places_settings_if import (
    SavedPlaceKey,
    SavedPlacesSettingsRequestHandlerIf,
)
from ui.theme import ThemeBundle


class SavedPlacesSettingsPanel(tk.Frame, UiWidget):
    """Display saved destinations and emit local or map selection requests."""

    def __init__(
        self, parent: tk.Misc, requests: SavedPlacesSettingsRequestHandlerIf, theme: ThemeBundle
    ) -> None:
        ui = theme.ui
        super().__init__(
            parent, bg=ui.surface, highlightthickness=1, highlightbackground=ui.border
        )
        self._requests = requests
        self._details: dict[SavedPlaceKey, tk.StringVar] = {}
        for key in SavedPlaceKey:
            section = tk.Frame(self, bg=ui.surface)
            section.pack(fill=tk.X, padx=12, pady=(10, 6))
            tk.Label(
                section,
                text=key.value.title(),
                bg=ui.surface,
                fg=ui.accent_primary,
                font=("Sans", 13, "bold"),
            ).pack(anchor="w")
            detail = self._details[key] = tk.StringVar(master=self)
            tk.Label(section, textvariable=detail, bg=ui.surface, fg=ui.text).pack(anchor="w")
            actions = tk.Frame(section, bg=ui.surface)
            actions.pack(fill=tk.X, pady=3)
            for label, command in (
                ("Use current location", lambda slot=key: self._use_current(slot)),
                ("Choose on map", lambda slot=key: requests.request_choose_on_map(slot)),
            ):
                tk.Button(
                    actions,
                    text=label,
                    command=command,
                    bg=ui.control_background,
                    fg=ui.control_text,
                    activebackground=ui.control_active,
                    relief=tk.FLAT,
                    padx=9,
                    pady=5,
                ).pack(side=tk.LEFT, padx=(0, 6))
        self._status = tk.StringVar(master=self)
        tk.Label(self, textvariable=self._status, bg=ui.surface, fg=ui.text_muted).pack(
            anchor="w", padx=12, pady=(0, 8)
        )
        self._render()

    def _use_current(self, key: SavedPlaceKey) -> None:
        self._requests.request_use_current_location(key)
        self._render()

    def _render(self) -> None:
        state = self._requests.state
        destinations = ((SavedPlaceKey.HOME, state.home), (SavedPlaceKey.WORK, state.work))
        for key, destination in destinations:
            text = "Not set"
            if destination is not None:
                point = destination.position
                text = destination.address or (
                    f"{math.degrees(point.latitude_rad):.5f}°, "
                    f"{math.degrees(point.longitude_rad):.5f}°"
                )
            self._details[key].set(text)
        self._status.set(state.status)
