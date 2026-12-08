# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Reusable hue and saturation selector, independent of lighting hardware."""

from __future__ import annotations

import colorsys
import math
import tkinter as tk
from collections.abc import Callable

from ui.ui_widget import UiWidget

Rgb = tuple[int, int, int]


def color_at(dx: float, dy: float, radius: float) -> Rgb | None:
    """Return the full-value HSV color at a point relative to the center."""
    if radius <= 0 or math.hypot(dx, dy) > radius:
        return None
    hue = math.atan2(dy, dx) / math.tau % 1.0
    saturation = math.hypot(dx, dy) / radius
    red, green, blue = colorsys.hsv_to_rgb(hue, saturation, 1.0)
    return round(red * 255), round(green * 255), round(blue * 255)


class ColorWheel(tk.Canvas, UiWidget):
    """Select RGB colors without knowledge of their consumer."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        on_color: Callable[[Rgb], None],
        diameter: int = 180,
        background: str = "#111111",
    ) -> None:
        super().__init__(
            parent,
            width=diameter,
            height=diameter,
            bg=background,
            highlightthickness=0,
            bd=0,
        )
        self._on_color = on_color
        self._center = diameter / 2
        self._radius = self._center - 8
        self._marker: int | None = None
        self._selected: Rgb | None = None
        step = 3
        for y in range(0, diameter, step):
            for x in range(0, diameter, step):
                color = color_at(
                    x + step / 2 - self._center,
                    y + step / 2 - self._center,
                    self._radius,
                )
                if color is not None:
                    fill = "#%02x%02x%02x" % color
                    self.create_rectangle(x, y, x + step, y + step, fill=fill, outline=fill)
        self.bind("<Button-1>", self._preview)
        self.bind("<B1-Motion>", self._preview)
        self.bind("<ButtonRelease-1>", self._commit)

    def set_color(self, color: Rgb) -> None:
        """Update the marker without emitting a user request."""
        hue, saturation, _ = colorsys.rgb_to_hsv(*(channel / 255 for channel in color))
        distance = saturation * self._radius
        x = self._center + math.cos(hue * math.tau) * distance
        y = self._center + math.sin(hue * math.tau) * distance
        if self._marker is not None:
            self.delete(self._marker)
        self._marker = self.create_oval(
            x - 6,
            y - 6,
            x + 6,
            y + 6,
            outline="#000000" if sum(color) > 380 else "#ffffff",
            width=3,
        )

    def _preview(self, event: tk.Event[tk.Misc]) -> None:
        color = color_at(event.x - self._center, event.y - self._center, self._radius)
        if color is not None:
            self._selected = color
            self.set_color(color)

    def _commit(self, event: tk.Event[tk.Misc]) -> None:
        self._preview(event)
        color = self._selected
        self._selected = None
        if color is not None:
            self._on_color(color)
