# SPDX-License-Identifier: MIT
"""Canvas artwork and controls for the aircraft rail."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.theme import UiTheme
from ui.ui_widget import UiWidget

from .aircraft_illustration import draw_aircraft
from .aircraft_instruments import blend

_ASSETS = Path(__file__).resolve().parents[4] / "resources" / "images"
_INK = "#f1f5f9"


def rail_theme(canvas: tk.Misc, theme: UiTheme) -> UiTheme:
    """Use the aviation palette in dark mode and retain the ORC light palette."""
    red, green, blue = canvas.winfo_rgb(theme.background)
    if max(red, green, blue) > 32767:
        return theme
    return replace(
        theme,
        background="#07141f",
        surface="#0b202d",
        surface_alt="#122d3d",
        border="#365466",
        text=_INK,
        text_muted="#a9c4d4",
        accent_primary="#00bfff",
        accent_success="#91d500",
        control_background="#152936",
        control_active="#063950",
        control_text=_INK,
    )


def rounded(
    canvas: tk.Canvas,
    box: tuple[float, float, float, float],
    radius: int,
    fill: str,
    outline: str = "",
    *,
    tags: str = "",
) -> int:
    x1, y1, x2, y2 = box
    r = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    k = r * 0.55228475
    item = canvas.create_polygon(
        x1 + r,
        y1,
        x1 + r,
        y1,
        x2 - r,
        y1,
        x2 - r,
        y1,
        x2 - r + k,
        y1,
        x2,
        y1 + r - k,
        x2,
        y1 + r,
        x2,
        y1 + r,
        x2,
        y2 - r,
        x2,
        y2 - r,
        x2,
        y2 - r + k,
        x2 - r + k,
        y2,
        x2 - r,
        y2,
        x2 - r,
        y2,
        x1 + r,
        y2,
        x1 + r,
        y2,
        x1 + r - k,
        y2,
        x1,
        y2 - r + k,
        x1,
        y2 - r,
        x1,
        y2 - r,
        x1,
        y1 + r,
        x1,
        y1 + r,
        x1,
        y1 + r - k,
        x1 + r - k,
        y1,
        x1 + r,
        y1,
        splinesteps=9,
        fill=fill,
        outline=outline,
        tags=tags,
    )
    # Tk accepts this named spline mode through itemconfigure.
    canvas.itemconfigure(item, smooth="raw")
    return item


class AircraftHeader(tk.Canvas, UiWidget):
    """A locally bundled, illustrative aircraft hero with live identity and status."""

    def __init__(self, parent: tk.Misc, theme: UiTheme) -> None:
        super().__init__(parent, height=138, bg="#081a29", highlightthickness=0)
        self._theme = theme
        self._photos: dict[bool, tk.PhotoImage | None] = {}

    def draw(self, aircraft: AircraftPoint, *, compact: bool, stale: bool) -> None:
        width, height = self.winfo_width(), self.winfo_height()
        if width < 40:
            return
        self.delete("all")
        if compact not in self._photos:
            size = "compact" if compact else "wide"
            try:
                self._photos[compact] = tk.PhotoImage(
                    master=self,
                    file=str(_ASSETS / f"aircraft-hero-{size}.png"),
                )
            except tk.TclError:
                self._photos[compact] = None
        photo = self._photos[compact]
        if photo is not None:
            self.create_image(width, height, image=photo, anchor="se", tags="artwork")
            self.create_text(
                width - 7,
                height - 5,
                anchor="se",
                text="Illustration",
                fill="#e1eef7",
                font=("Helvetica", -9),
                tags="artwork",
            )
        else:
            draw_aircraft(self, self._theme, width - 68, height / 2, 0.68 if compact else 1)
        x = 11
        title_y = 23 if compact else 29
        draw_aircraft(self, self._theme, x + 10, title_y, 0.28)
        title_size = 24 if compact else 32
        title = self.create_text(
            x + 26,
            title_y,
            anchor="w",
            text=(aircraft.callsign or aircraft.icao)[:10],
            fill=_INK,
            font=("Helvetica", -title_size, "bold"),
        )
        bounds = self.bbox(title)
        available = width - 91
        if bounds and bounds[2] - bounds[0] > available:
            self.itemconfigure(
                title,
                font=(
                    "Helvetica",
                    -max(12, title_size * available // (bounds[2] - bounds[0])),
                    "bold",
                ),
            )
        self.create_text(
            x,
            47 if compact else 59,
            anchor="w",
            text=f"ICAO: {aircraft.icao.upper()}",
            fill="#d7e6f2",
            font=("Helvetica", -13 if compact else -17),
        )
        status = "STALE" if stale else "TRACKING"
        color = "#ffd257" if stale else "#91d500"
        y = 70 if compact else 86
        badge = self.create_text(
            x + 20,
            y,
            text=status,
            anchor="w",
            fill=color,
            font=("Helvetica", -11 if compact else -13, "bold"),
        )
        bounds = self.bbox(badge)
        if bounds:
            background = rounded(self, (x, y - 10, bounds[2] + 7, y + 10), 8, "#102c1e", color)
            self.tag_lower(background, badge)
        draw_symbol(self, "Follow", x + 10, y, 0.42, color)
        if aircraft.simulated:
            self.create_text(
                x,
                y + 19,
                text="SIMULATED",
                anchor="w",
                fill="#bfe4fc",
                font=("Helvetica", -10, "bold"),
            )


def draw_symbol(
    canvas: tk.Canvas,
    name: str,
    x: float,
    y: float,
    scale: float,
    color: str,
) -> None:
    """Draw the action or instrument icon in its own 24-pixel coordinate space."""

    def line(*coords: float) -> None:
        canvas.create_line(
            *(
                offset + coordinate * scale
                for coordinate, offset in zip(coords, (x, y) * (len(coords) // 2), strict=True)
            ),
            fill=color,
            width=max(1, 2.35 * scale),
            capstyle=tk.ROUND,
            joinstyle=tk.ROUND,
        )

    def circle(dx: float, dy: float, radius: float, *, solid: bool = False) -> None:
        canvas.create_oval(
            x + (dx - radius) * scale,
            y + (dy - radius) * scale,
            x + (dx + radius) * scale,
            y + (dy + radius) * scale,
            fill=color if solid else "",
            outline=color,
            width=max(1, 2.35 * scale),
        )

    if name == "Follow":
        circle(0, 0, 8)
        circle(0, 0, 1.5, solid=True)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            line(6 * dx, 6 * dy, 12 * dx, 12 * dy)
    elif name == "Trail":
        circle(-9, -7, 2, solid=True)
        circle(8, 8, 2, solid=True)
        line(-7, -7, 6, -7, 10, -4, 6, -1, -3, -1, -8, 2, -5, 5, 5, 5, 8, 8)
    elif name == "More":
        for dx in (-8, 0, 8):
            circle(dx, 0, 1.6, solid=True)
    elif name == "Altitude":
        line(-11, 8, -4, -7, 1, 0, 5, -9, 12, 8, -11, 8)
        line(-7, -1, -4, -2, -1, 1, 4, -3, 7, -1)
    elif name == "Ground speed":
        canvas.create_arc(
            x - 10 * scale,
            y - 10 * scale,
            x + 10 * scale,
            y + 10 * scale,
            start=-28,
            extent=236,
            style=tk.ARC,
            outline=color,
            width=max(1, 2.35 * scale),
        )
        line(-8, 2, -6, 1)
        line(-5, -6, -4, -4)
        line(0, -9, 0, -7)
        line(0, 3, 6, -4)
        line(8, 1, 9, 2)
    elif name == "Vertical rate":
        line(-5, 7, -5, -8, -9, -4)
        line(-5, -8, -1, -4)
        line(5, -7, 5, 8, 1, 4)
        line(5, 8, 9, 4)
    elif name == "Distance":
        line(-7, -3, -6, -7, 0, -10, 6, -7, 7, -3, 5, 2, 0, 10, -5, 2, -7, -3)
        circle(0, -3, 2, solid=True)
    else:
        line(-10, 1, 10, -9, 2, 10, -1, 2, -10, 1)
        line(-1, 2, 10, -9)


class RailAction(tk.Canvas, UiWidget):
    """One focusable, touch-sized Canvas control with icon and label."""

    def __init__(
        self,
        parent: tk.Misc,
        theme: UiTheme,
        label: str,
        command: Callable[[], None],
    ) -> None:
        super().__init__(
            parent,
            height=66,
            width=1,
            bg=theme.background,
            highlightthickness=0,
            takefocus=True,
        )
        self.active = False
        self._enabled = True
        self._theme = theme
        self._label = label
        self._command = command
        for event in ("<Configure>", "<FocusIn>", "<FocusOut>"):
            self.bind(event, lambda _event: self._draw())
        self.bind("<ButtonPress-1>", lambda _event: self.focus_set())
        self.bind("<ButtonRelease-1>", self._release)
        for event in ("<space>", "<Return>"):
            self.bind(event, lambda _event: self.invoke())

    def _release(self, event: tk.Event[tk.Misc]) -> None:
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def invoke(self) -> None:
        if self._enabled:
            self._command()

    def set_state(self, active: bool, *, enabled: bool = True) -> None:
        if (self.active, self._enabled) != (active, enabled):
            self.active, self._enabled = active, enabled
            self.configure(takefocus=enabled)
            self._draw()

    def _draw(self) -> None:
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 24 or height < 24:
            return
        theme = self._theme
        focused = self.focus_get() is self
        outline = theme.accent_primary if self.active or focused else theme.border
        fill = theme.control_background
        if self.active:
            fill = blend(self, fill, theme.accent_primary, 0.24)
        color = (
            theme.text_muted
            if not self._enabled
            else theme.accent_primary
            if self.active
            else theme.control_text
        )
        rounded(self, (1, 1, width - 2, height - 2), 11, fill, outline)
        draw_symbol(
            self, self._label, width / 2, height * 0.34, 0.73 if height < 60 else 0.95, color
        )
        self.create_text(
            width / 2,
            height * 0.76,
            text=self._label,
            fill=theme.control_text if self._enabled else theme.text_muted,
            font=("Helvetica", -14, "bold"),
        )
