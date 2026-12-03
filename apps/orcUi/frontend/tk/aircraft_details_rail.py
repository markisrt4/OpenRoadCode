# SPDX-License-Identifier: MIT
"""Transient Tk aircraft details presentation."""

import math
import tkinter as tk

from ui.adsb.aircraft_details_ui_if import (
    AircraftDetailsRequestHandlerIf,
    AircraftDetailsState,
    AircraftDetailsUiIf,
)


class AircraftDetailsRail(tk.Frame, AircraftDetailsUiIf):
    """Display selected aircraft without rebuilding widgets on telemetry updates."""

    def __init__(
        self, parent: tk.Misc, panel: tk.Widget, handler: AircraftDetailsRequestHandlerIf,
        *, background: str = "#18232e", foreground: str = "white",
    ) -> None:
        super().__init__(parent, width=300, bg=background)
        self._panel = panel
        self._target_width = 0
        self._width = 0
        self._animation: str | None = None
        self.pack_propagate(False)
        self._title = tk.StringVar(master=self)
        self._details = tk.StringVar(master=self)
        tk.Button(
            self, text="Close", command=lambda: handler.request_aircraft_details_expanded(False)
        ).pack(side=tk.TOP, anchor=tk.E, padx=12, pady=8)
        tk.Label(
            self, textvariable=self._title, bg=background, fg=foreground, font=("TkDefaultFont", 18)
        ).pack(anchor=tk.W, padx=16, pady=8)
        tk.Label(
            self, textvariable=self._details, bg=background, fg=foreground, justify=tk.LEFT,
            anchor=tk.NW, font=("TkDefaultFont", 12),
        ).pack(fill=tk.BOTH, expand=True, padx=16, pady=8)

    def set_aircraft_details_state(self, state: AircraftDetailsState) -> None:
        """Render the current aircraft details.
        @param state Immutable presentation snapshot.
        """
        aircraft = state.aircraft
        if not state.expanded or aircraft is None:
            self._resize_to(0)
            return
        self._title.set(aircraft.callsign or aircraft.icao)
        altitude = aircraft.position.altitude_m if aircraft.position is not None else None
        values = (
            ("ICAO", aircraft.icao),
            ("Altitude", _value(altitude, 1 / 0.3048, "ft")),
            ("Ground speed", _value(aircraft.speed_m_s, 3600 / 1852, "kt")),
            ("Ground track", _value(aircraft.heading_rad, 180 / math.pi, "°")),
            ("Vertical rate", _value(aircraft.vertical_speed_m_s, 60 / 0.3048, "ft/min")),
            ("Distance", _value(state.distance_m, 1 / 1609.344, "mi")),
            ("Bearing", _value(state.bearing_rad, 180 / math.pi, "°")),
        )
        self._details.set("\n\n".join(f"{label}: {value}" for label, value in values))
        self._resize_to(300)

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
        return "Unavailable"
    return f"{value * factor:,.0f} {unit}"
