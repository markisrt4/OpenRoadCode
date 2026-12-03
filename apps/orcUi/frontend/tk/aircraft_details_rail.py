# SPDX-License-Identifier: MIT
"""Themed, animated aircraft instrument rail."""

import math
import tkinter as tk
from collections import deque

from ui.adsb.aircraft_details_ui_if import (
    AircraftDetailsRequestHandlerIf,
    AircraftDetailsState,
    AircraftDetailsUiIf,
)
from ui.theme import UiTheme


class AircraftDetailsRail(tk.Frame, AircraftDetailsUiIf):
    """Present live aircraft instruments using persistent widgets."""

    def __init__(
        self,
        parent: tk.Misc,
        panel: tk.Widget,
        handler: AircraftDetailsRequestHandlerIf,
        *,
        theme: UiTheme,
    ) -> None:
        super().__init__(parent, width=300, bg=theme.background)
        self._panel = panel
        self._theme = theme
        self._target_width = 0
        self._width = 0
        self._animation: str | None = None
        self._icao: str | None = None
        self._history: deque[tuple[float, float]] = deque(maxlen=120)
        self.pack_propagate(False)
        header = tk.Frame(self, bg=theme.surface, padx=12, pady=10)
        header.pack(fill=tk.X, padx=8, pady=8)
        tk.Button(
            header, text="×", font=("TkDefaultFont", 16), relief=tk.FLAT,
            bg=theme.control_background, fg=theme.control_text,
            command=lambda: handler.request_aircraft_details_expanded(False),
        ).pack(side=tk.RIGHT, anchor=tk.N)
        self._title = tk.StringVar(master=self)
        self._identity = tk.StringVar(master=self)
        tk.Label(
            header, textvariable=self._title, bg=theme.surface, fg=theme.text,
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor=tk.W)
        tk.Label(
            header, textvariable=self._identity, bg=theme.surface, fg=theme.text_muted,
        ).pack(anchor=tk.W)
        tk.Label(
            header, text="AIRCRAFT TRACKING", bg=theme.surface, fg=theme.accent_primary,
            font=("TkDefaultFont", 10, "bold"),
        ).pack(anchor=tk.W, pady=(6, 0))
        instruments = tk.Frame(self, bg=theme.background)
        instruments.pack(fill=tk.X, padx=5)
        self._values: list[tk.StringVar] = []
        for index, name in enumerate(
            ("Altitude", "Ground speed", "Track", "Vertical rate", "Distance", "Bearing")
        ):
            card = tk.Frame(
                instruments, bg=theme.surface, highlightbackground=theme.border,
                highlightthickness=1, padx=8, pady=8,
            )
            card.grid(row=index // 2, column=index % 2, sticky="nsew", padx=3, pady=3)
            instruments.columnconfigure(index % 2, weight=1, uniform="instrument")
            tk.Label(
                card, text=name, bg=theme.surface, fg=theme.text_muted,
                font=("TkDefaultFont", 10),
            ).pack(anchor=tk.W)
            value = tk.StringVar(master=self, value="—")
            self._values.append(value)
            tk.Label(
                card, textvariable=value, bg=theme.surface,
                fg=theme.accent_primary if index == 0 else theme.text,
                font=("TkDefaultFont", 14, "bold"),
            ).pack(anchor=tk.W)
        tk.Label(
            self, text="ALTITUDE HISTORY · FT", bg=theme.background,
            fg=theme.text_muted, font=("TkDefaultFont", 10, "bold"),
        ).pack(anchor=tk.W, padx=12, pady=(12, 4))
        self._chart = tk.Canvas(
            self, height=100, bg=theme.surface, highlightthickness=0,
        )
        self._chart.pack(fill=tk.X, padx=8)
        self._chart.bind("<Configure>", lambda _event: self._draw_history())

    def set_aircraft_details_state(self, state: AircraftDetailsState) -> None:
        """Update instruments from the immutable presentation snapshot.
        @param state Current aircraft details.
        """
        aircraft = state.aircraft
        if not state.expanded or aircraft is None:
            self._resize_to(0)
            return
        if self._icao != aircraft.icao:
            self._history.clear()
            self._icao = aircraft.icao
        self._title.set(aircraft.callsign or aircraft.icao)
        self._identity.set(f"ICAO: {aircraft.icao}")
        altitude = aircraft.position.altitude_m if aircraft.position is not None else None
        values = (
            _value(altitude, 1 / 0.3048, "ft"),
            _value(aircraft.speed_m_s, 3600 / 1852, "kt"),
            _value(aircraft.heading_rad, 180 / math.pi, "°"),
            _value(aircraft.vertical_speed_m_s, 60 / 0.3048, "ft/min"),
            _value(state.distance_m, 1 / 1609.344, "mi"),
            _value(state.bearing_rad, 180 / math.pi, "°"),
        )
        for variable, value in zip(self._values, values, strict=True):
            variable.set(value)
        stamp = aircraft.last_seen
        if altitude is not None and stamp is not None and math.isfinite(altitude) and math.isfinite(stamp):
            if not self._history or stamp > self._history[-1][0]:
                self._history.append((stamp, altitude / 0.3048))
        self._draw_history()
        self._resize_to(300)

    def _draw_history(self) -> None:
        chart = self._chart
        chart.delete("all")
        width, height = chart.winfo_width(), chart.winfo_height()
        if width < 80 or height < 40:
            return
        if not self._history:
            chart.create_text(width / 2, height / 2, text="Awaiting altitude data", fill=self._theme.text_muted)
            return
        low = min(0.0, min(value for _, value in self._history))
        high = max(low + 1000, max(value for _, value in self._history) * 1.1)
        left, right, top, bottom = 48, width - 8, 10, height - 12
        for fraction in (0.0, 0.5, 1.0):
            y = bottom - fraction * (bottom - top)
            chart.create_line(left, y, right, y, fill=self._theme.border)
            chart.create_text(left - 5, y, anchor="e", text=f"{low + fraction * (high-low):,.0f}", fill=self._theme.text_muted)
        start, end = self._history[0][0], self._history[-1][0]
        points = [
            (left + (stamp-start)/max(1.0, end-start)*(right-left),
             bottom - (value-low)/(high-low)*(bottom-top))
            for stamp, value in self._history
        ]
        if len(points) > 1:
            chart.create_line(*[coordinate for point in points for coordinate in point], fill=self._theme.accent_primary, width=2)
        else:
            x, y = points[0]
            chart.create_oval(x-2, y-2, x+2, y+2, fill=self._theme.accent_primary, outline="")

    def _resize_to(self, width: int) -> None:
        self._target_width = width
        if self._animation is None and self._width != width:
            self._animate()

    def _animate(self) -> None:
        self._animation = None
        delta = self._target_width - self._width
        self._width += max(-30, min(30, delta))
        if self._width == 0:
            self.pack_forget()
        else:
            self.configure(width=self._width)
            if not self.winfo_manager():
                self.pack(side=tk.RIGHT, fill=tk.Y, before=self._panel)
        if self._width != self._target_width:
            self._animation = self.after(16, self._animate)

    def destroy(self) -> None:
        if self._animation is not None:
            self.after_cancel(self._animation)
            self._animation = None
        super().destroy()


def _value(value: float | None, factor: float, unit: str) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    return f"{value * factor:,.0f} {unit}"
