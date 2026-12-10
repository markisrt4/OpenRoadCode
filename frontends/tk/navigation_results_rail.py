# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""A dedicated scrollable rail for navigation search results."""

import base64
import tkinter as tk
from collections.abc import Callable

from ui import UiWidget
from ui.navigation.poi_models import PoiCategory, PointOfInterest

_CATEGORY_GLYPH = {
    PoiCategory.FOOD: "◉",
    PoiCategory.FUEL: "◈",
    PoiCategory.GROCERY: "▦",
    PoiCategory.TRANSIT: "▤",
}


class NavigationResultsRail(tk.Frame, UiWidget):
    """Display place names, optional logos, and distances."""

    def __init__(self, parent, theme, back: Callable[[], None], select) -> None:
        super().__init__(
            parent, bg=theme.surface, highlightthickness=1, highlightbackground=theme.border
        )
        self._theme = theme
        self._select = select
        self._images: list[tk.PhotoImage] = []
        header = tk.Frame(self, bg=theme.surface)
        header.pack(fill=tk.X)
        tk.Label(
            header,
            text="Nearby results",
            bg=theme.surface,
            fg=theme.text,
            font=("Sans", 13, "bold"),
        ).pack(
            side=tk.LEFT, padx=8, pady=6
        )
        self._button(header, "Back", back).pack(side=tk.RIGHT, padx=6, pady=6)
        self.canvas = tk.Canvas(self, bg=theme.surface, highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.results = tk.Frame(self.canvas, bg=theme.surface)
        window = self.canvas.create_window(0, 0, window=self.results, anchor="nw")
        self.canvas.bind(
            "<Configure>", lambda event: self.canvas.itemconfigure(window, width=event.width)
        )
        self.results.bind(
            "<Configure>",
            lambda _event: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )

    def set_theme(self, theme) -> None:
        """Use the latest rail palette when rebuilding results."""
        self._theme = theme
        self.configure(highlightbackground=theme.border)

    def render(self, places: tuple[PointOfInterest, ...]) -> None:
        for child in self.results.winfo_children():
            child.destroy()
        self._images.clear()
        self.canvas.yview_moveto(0)
        for place in places:
            picture = self._icon(place)
            glyph = _CATEGORY_GLYPH.get(place.category, "•")
            text = place.name if picture else f"{glyph}  {place.name}"
            if place.distance_m is not None:
                miles = place.distance_m / 1609.344
                distance = (
                    f"{round(place.distance_m / 0.3048)} ft" if miles < 0.1 else f"{miles:.1f} mi"
                )
                text += f"\n{distance} away"
            row = self._button(
                self.results,
                text,
                lambda selected=place: self._select(selected),
                image=picture or "",
                compound=tk.LEFT,
                anchor="w",
                justify=tk.LEFT,
                wraplength=155,
            )
            row.pack(fill=tk.X, padx=6, pady=3)

    def _button(self, parent, label, action, **options):
        theme = self._theme
        return tk.Button(
            parent,
            text=label,
            command=action,
            bg=theme.control_background,
            fg=theme.control_text,
            activebackground=theme.control_active,
            activeforeground=theme.text,
            highlightthickness=1,
            highlightbackground=theme.border,
            highlightcolor=theme.accent_primary,
            relief=tk.FLAT,
            bd=0,
            padx=8,
            pady=8,
            **options,
        )

    def _icon(self, place: PointOfInterest) -> tk.PhotoImage | None:
        if place.icon is None:
            return None
        try:
            image = tk.PhotoImage(master=self, data=base64.b64encode(place.icon.data)).subsample(2)
        except tk.TclError:
            return None
        self._images.append(image)
        return image
