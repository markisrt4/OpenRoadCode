# SPDX-License-Identifier: MIT
"""Display formatting and Canvas primitives for the aircraft rail."""

import math
import tkinter as tk
from collections import deque

from ui.adsb.aircraft_details_ui_if import AircraftDetailsState
from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.theme import UiTheme

FEET_PER_METRE = 1 / 0.3048
KNOTS_PER_METRE_SECOND = 3600 / 1852
INSTRUMENTS = (
    ("Altitude", "ft"),
    ("Ground speed", "kt"),
    ("Track", "°"),
    ("Vertical rate", "ft/min"),
    ("Distance", "NM"),
    ("Bearing", "°"),
)


def value(number: float | None, factor: float = 1, unit: str = "") -> str:
    if number is None or not math.isfinite(number):
        return "—"
    return f"{number * factor:,.0f}{' ' + unit if unit else ''}"


def _direction(radians: float | None) -> str:
    if radians is None or not math.isfinite(radians):
        return "—"
    return f"{round(math.degrees(radians)) % 360:03d}"


def altitude_m(aircraft: AircraftPoint) -> float | None:
    if aircraft.altitude_m is not None:
        return aircraft.altitude_m
    return aircraft.position.altitude_m if aircraft.position is not None else None


def instrument_values(state: AircraftDetailsState) -> tuple[str, ...]:
    aircraft = state.aircraft
    if aircraft is None or state.stale or aircraft.stale:
        return ("—",) * len(INSTRUMENTS)
    return (
        value(altitude_m(aircraft), FEET_PER_METRE),
        value(aircraft.speed_m_s, KNOTS_PER_METRE_SECOND),
        _direction(aircraft.heading_rad),
        value(aircraft.vertical_speed_m_s, 60 * FEET_PER_METRE),
        value(state.distance_m, 1 / 1852),
        _direction(state.bearing_rad),
    )


class AltitudeHistory:
    """Selected-track samples in SI, including gaps in available altitude."""

    def __init__(self) -> None:
        self.samples: deque[tuple[float, float | None]] = deque(maxlen=120)

    def clear(self) -> None:
        self.samples.clear()

    def record(self, aircraft: AircraftPoint, *, stale: bool) -> bool:
        stamp = aircraft.last_seen
        if stale or stamp is None or not math.isfinite(stamp):
            return False
        if self.samples and stamp <= self.samples[-1][0]:
            return False
        altitude = altitude_m(aircraft)
        if altitude is not None and not math.isfinite(altitude):
            altitude = None
        self.samples.append((stamp, altitude))
        while self.samples[0][0] < stamp - 300:
            self.samples.popleft()
        return True


def blend(canvas: tk.Canvas, start: str, end: str, fraction: float) -> str:
    channels = zip(canvas.winfo_rgb(start), canvas.winfo_rgb(end), strict=True)
    return "#" + "".join(f"{round((a + (b - a) * fraction) / 257):02x}" for a, b in channels)


def draw_history(canvas: tk.Canvas, history: AltitudeHistory, theme: UiTheme) -> None:
    canvas.delete("all")
    width, height = canvas.winfo_width(), canvas.winfo_height()
    if width < 100 or height < 28:
        return
    canvas.create_line(0, 1, width, 1, fill=theme.border)
    canvas.create_text(
        width - 6,
        12,
        text="Altitude (ft)",
        anchor="e",
        fill=theme.text,
        font=("Helvetica", -11),
    )
    samples = history.samples
    feet = [altitude * FEET_PER_METRE for _, altitude in samples if altitude is not None]
    if not feet:
        canvas.create_text(
            width / 2,
            height / 2,
            text="Awaiting altitude data",
            fill=theme.text_muted,
        )
        return
    step = max(100, math.ceil((max(feet) - min(feet)) / 200) * 100)
    low = math.floor(min(feet) / step) * step
    high = max(low + step, math.ceil(max(feet) / step) * step)
    plot_height = min(126, height - 26)
    left, right, top, bottom = 47, width - 5, 20, 20 + plot_height
    ticks = (0.0, 0.5, 1.0) if plot_height >= 42 else (0.0, 1.0)
    for fraction in ticks:
        y = bottom - fraction * (bottom - top)
        canvas.create_line(left, y, right, y, fill=theme.border)
        canvas.create_text(
            left - 5,
            y,
            anchor="e",
            text=f"{low + fraction * (high - low):,.0f}",
            fill=theme.text_muted,
            font=("Helvetica", -10),
        )
    first, last = samples[0][0], samples[-1][0]
    span = last - first
    segments: list[list[tuple[float, float]]] = [[]]
    previous = first
    for stamp, altitude in samples:
        if (altitude is None or stamp - previous > 15) and segments[-1]:
            segments.append([])
        previous = stamp
        if altitude is None:
            continue
        x = left + (stamp - first) / span * (right - left) if span > 0 else right
        y = bottom - (altitude * FEET_PER_METRE - low) / (high - low) * (bottom - top)
        segments[-1].append((x, y))
    fill = blend(canvas, theme.surface, theme.accent_primary, 0.22)
    for segment in segments:
        if len(segment) >= 2:
            coords = [coordinate for point in segment for coordinate in point]
            canvas.create_polygon(
                segment[0][0],
                bottom,
                *coords,
                segment[-1][0],
                bottom,
                fill=fill,
                outline="",
            )
            canvas.create_line(
                *coords, fill=blend(canvas, theme.accent_primary, theme.text, 0.27), width=3
            )
        elif segment:
            x, y = segment[0]
            canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill=theme.accent_primary, outline="")
