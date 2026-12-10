# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT
"""Display ordering availability and label the explicit Play Store action."""

import tkinter as tk

from ui.navigation.poi_models import PoiAppAvailability
from ui.ui_widget import UiWidget

_LABELS = {
    PoiAppAvailability.INSTALLED: ("Order in app", "App installed", False),
    PoiAppAvailability.NOT_INSTALLED: ("Order on website", "Install app from Google Play", True),
    PoiAppAvailability.UNKNOWN: ("Order in app or on web", "Find app on Google Play", True),
    PoiAppAvailability.WEB_ONLY: ("Order on website", "Website ordering only", False),
}


class PoiAppIndicator(tk.Frame, UiWidget):
    """Keep ordering and installation actions distinct and readable."""

    def __init__(self, parent, *, theme, open_store, order_button=None):
        super().__init__(parent, bg=theme.surface_alt)
        self._order = order_button
        self._open_store = open_store
        self._enabled = True
        self._can_open = False
        self._status = tk.Label(self, bg=theme.surface_alt, fg=theme.text_muted)
        self._status.pack()
        self._store = tk.Button(
            self,
            command=self.invoke,
            bg=theme.control_background,
            fg=theme.text,
            padx=8,
            pady=4,
        )
        self.set_availability(PoiAppAvailability.UNKNOWN)

    def set_enabled(self, enabled):
        """! @brief Grant or relinquish output control for the host audio analyzer.
        @param self Instance of PoiAppIndicator.
        @param enabled True to grant analyzer ownership.
        """
        self._enabled = enabled
        self._store.configure(state=tk.NORMAL if enabled and self._can_open else tk.DISABLED)

    def invoke(self):
        if self._enabled and self._can_open:
            self._open_store()

    def set_availability(self, availability):
        order_label, detail, self._can_open = _LABELS[availability]
        if self._order is not None and self._order.winfo_exists():
            self._order.configure(text=order_label)
        if self._can_open:
            self._status.pack_forget()
            self._store.configure(text=detail)
            self._store.pack()
        else:
            self._store.pack_forget()
            self._status.configure(text=detail)
            self._status.pack()
        self.set_enabled(self._enabled)
