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
        on_preview: Callable[[Rgb], None] | None = None,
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
        self._on_preview = on_preview
        self._enabled = True
        self._background = bytes(channel // 257 for channel in self.winfo_rgb(background))
        self._center = 0.0
        self._radius = 0.0
        self._marker: int | None = None
        self._selected: Rgb | None = None
        self._displayed: Rgb | None = None
        self._wheel_image: tk.PhotoImage | None = None
        self.resize(diameter)
        self.bind("<Button-1>", self._preview)
        self.bind("<B1-Motion>", self._preview)
        self.bind("<ButtonRelease-1>", self._commit)

    def set_enabled(self, enabled: bool) -> None:
        """Enable pointer interaction and clear any interrupted gesture."""
        self._enabled = enabled
        if not enabled:
            self._selected = None
        self.configure(state="normal" if enabled else "disabled")

    def resize(self, diameter: int) -> None:
        """Redraw the wheel and retain its marker at the new size."""
        self.configure(width=diameter, height=diameter)
        self._center = diameter / 2
        self._radius = self._center - 8
        raster = bytearray()
        for y in range(diameter):
            for x in range(diameter):
                color = color_at(x + 0.5 - self._center, y + 0.5 - self._center, self._radius)
                raster.extend(color if color is not None else self._background)
        header = f"P6 {diameter} {diameter} 255\n".encode("ascii")
        self._wheel_image = tk.PhotoImage(master=self, data=header + raster, format="PPM")
        self.delete("wheel")
        self.create_image(0, 0, image=self._wheel_image, anchor="nw", tags=("wheel",))
        self.tag_lower("wheel")
        displayed, self._displayed = self._displayed, None
        self.set_color(displayed)

    def set_color(self, color: Rgb | None) -> None:
        """Synchronize the marker without emitting a user request."""
        if color == self._displayed:
            return
        self._displayed = color
        if self._marker is not None:
            self.delete(self._marker)
            self._marker = None
        if color is None:
            return
        hue, saturation, _ = colorsys.rgb_to_hsv(*(channel / 255 for channel in color))
        distance = saturation * self._radius
        x = self._center + math.cos(hue * math.tau) * distance
        y = self._center + math.sin(hue * math.tau) * distance
        self._marker = self.create_oval(
            x - 6,
            y - 6,
            x + 6,
            y + 6,
            outline="#000000" if sum(color) > 380 else "#ffffff",
            width=3,
        )

    def _preview(self, event: tk.Event[tk.Misc]) -> None:
        if not self._enabled:
            return
        color = color_at(event.x - self._center, event.y - self._center, self._radius)
        if color is not None:
            self._selected = color
            self.set_color(color)
            if self._on_preview is not None:
                self._on_preview(color)

    def _commit(self, event: tk.Event[tk.Misc]) -> None:
        self._preview(event)
        color = self._selected
        self._selected = None
        if color is not None:
            self._on_color(color)
