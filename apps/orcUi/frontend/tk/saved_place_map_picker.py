# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Explicitly confirm the current map center as a saved destination."""

import tkinter as tk
from collections.abc import Callable

from ui import UiWidget
from ui.navigation import GeoPoint
from ui.navigation.saved_places_settings_if import SavedPlaceKey
from ui.theme import ThemeBundle


class SavedPlaceMapPicker(tk.Frame, UiWidget):
    """Offer a nonmodal save or cancel control beneath the map."""

    def __init__(
        self,
        parent: tk.Misc,
        key: SavedPlaceKey,
        theme: ThemeBundle,
        center: Callable[[], GeoPoint | None],
        save: Callable[[GeoPoint], bool],
        cancel: Callable[[], None],
    ) -> None:
        ui = theme.ui
        super().__init__(
            parent, bg=ui.surface, highlightthickness=1, highlightbackground=ui.border
        )
        self._center = center
        self._save = save
        self._status = tk.StringVar(
            master=self, value=f"Center the map on {key.value.title()}."
        )
        tk.Label(self, textvariable=self._status, bg=ui.surface, fg=ui.text).pack(
            side=tk.LEFT, padx=10, pady=6
        )
        for label, command in (("Cancel", cancel), ("Save map center", self._confirm)):
            tk.Button(
                self,
                text=label,
                command=command,
                bg=ui.control_background,
                fg=ui.control_text,
                activebackground=ui.control_active,
                relief=tk.FLAT,
                padx=9,
                pady=5,
            ).pack(side=tk.RIGHT, padx=4, pady=4)

    def _confirm(self) -> None:
        point = self._center()
        if point is None:
            self._status.set("Wait for the road map, then try again.")
        elif not self._save(point):
            self._status.set("Could not save this destination. Try another location.")
