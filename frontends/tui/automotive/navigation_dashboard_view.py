# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Reusable curses presentation for navigation snapshots."""

from __future__ import annotations

import curses
import math
from typing import Protocol

from common.units import (
    UnitSystem,
    meters_per_second_squared_to_feet_per_second_squared,
    meters_per_second_to_miles_per_hour,
    meters_to_feet,
    radians_per_second_to_degrees_per_second,
)
from common.units.conversions import radians_to_degrees
from frontends.tui.curses_helpers import addstr, format_value

ACCELERATION_MODES = ("raw", "linear", "both")


class VectorSnapshot(Protocol):
    x: float
    y: float
    z: float


class PositionSnapshot(Protocol):
    latitude_rad: float | None
    longitude_rad: float | None
    altitude_m: float | None
    fix_mode: int | None
    satellites_used: int | None

    @property
    def has_fix(self) -> bool: ...


class NavigationSnapshot(Protocol):
    timestamp: object
    heading_rad: float | None
    pitch_rad: float | None
    roll_rad: float | None
    acceleration_mps2: VectorSnapshot | None
    linear_acceleration_mps2: VectorSnapshot | None
    angular_velocity_rad_s: VectorSnapshot | None
    gps: PositionSnapshot | None
    ground_speed_m_s: float | None
    course_rad: float | None


def navigation_fields(
    state: NavigationSnapshot | None,
    gps_enabled: bool,
    acceleration_mode: str = "both",
    unit_system: UnitSystem = UnitSystem.IMPERIAL,
) -> tuple[tuple[str, str], ...]:
    """Return formatted labels and values in the requested presentation units."""
    if acceleration_mode not in ACCELERATION_MODES:
        raise ValueError(f"invalid acceleration mode: {acceleration_mode}")
    fields: list[tuple[str, str]] = []
    if state is None:
        fields.extend((label, "--") for label in ("Heading", "Pitch", "Roll"))
    else:
        fields.extend(
            (
                ("Heading", format_value(radians_to_degrees(state.heading_rad), "°", 2)),
                ("Pitch", format_value(radians_to_degrees(state.pitch_rad), "°", 2)),
                ("Roll", format_value(radians_to_degrees(state.roll_rad), "°", 2)),
            )
        )
    if acceleration_mode in ("raw", "both"):
        fields.extend(
            _acceleration_fields(
                state.acceleration_mps2 if state is not None else None, "Raw accel", unit_system
            )
        )
    if acceleration_mode in ("linear", "both"):
        fields.extend(
            _acceleration_fields(
                state.linear_acceleration_mps2 if state is not None else None,
                "Linear accel",
                unit_system,
            )
        )
    angular = state.angular_velocity_rad_s if state is not None else None
    for axis in ("X", "Y", "Z"):
        value = getattr(angular, axis.lower()) if angular is not None else None
        if unit_system == UnitSystem.IMPERIAL:
            value = radians_per_second_to_degrees_per_second(value)
            angular_unit = "°/s"
        else:
            angular_unit = "rad/s"
        fields.append((f"Angular velocity {axis}", format_value(value, angular_unit, 4)))
    if not gps_enabled:
        return tuple(fields)
    gps = state.gps if state is not None else None
    altitude = gps.altitude_m if gps else None
    speed = state.ground_speed_m_s if state is not None else None
    course = state.course_rad if state is not None else None
    if unit_system == UnitSystem.IMPERIAL:
        altitude = meters_to_feet(altitude)
        altitude_unit = "ft"
        speed = meters_per_second_to_miles_per_hour(speed)
        speed_unit = "mph"
    else:
        altitude_unit = "m"
        speed_unit = "m/s"
    fields.extend(
        (
            ("GPS fix", f"{gps.fix_mode}D" if gps is not None and gps.has_fix else "Waiting"),
            (
                "Latitude",
                format_value(radians_to_degrees(gps.latitude_rad if gps else None), "°", 6),
            ),
            (
                "Longitude",
                format_value(radians_to_degrees(gps.longitude_rad if gps else None), "°", 6),
            ),
            ("Altitude", format_value(altitude, altitude_unit, 1)),
            ("Ground speed", format_value(speed, speed_unit, 2)),
            ("Course over ground", format_value(radians_to_degrees(course), "°", 1)),
            (
                "Satellites",
                str(gps.satellites_used) if gps and gps.satellites_used is not None else "--",
            ),
        )
    )
    return tuple(fields)


def _acceleration_fields(
    acceleration: VectorSnapshot | None, label_prefix: str, unit_system: UnitSystem
) -> tuple[tuple[str, str], ...]:
    if acceleration is None:
        return tuple((f"{label_prefix} {axis}", "--") for axis in ("X", "Y", "Z", "total"))
    values = (acceleration.x, acceleration.y, acceleration.z)
    total = math.sqrt(sum(value**2 for value in values))
    if unit_system == UnitSystem.IMPERIAL:
        values = tuple(
            meters_per_second_squared_to_feet_per_second_squared(value) for value in values
        )
        total = meters_per_second_squared_to_feet_per_second_squared(total)
        unit = "ft/s²"
    else:
        unit = "m/s²"
    return (
        (f"{label_prefix} X", format_value(values[0], unit, 3)),
        (f"{label_prefix} Y", format_value(values[1], unit, 3)),
        (f"{label_prefix} Z", format_value(values[2], unit, 3)),
        (f"{label_prefix} total", format_value(total, unit, 3)),
    )


class NavigationDashboardView:
    """Render navigation snapshots into a curses window."""

    def __init__(self, unit_system: UnitSystem = UnitSystem.IMPERIAL) -> None:
        self._unit_system = unit_system

    def render(
        self,
        screen,
        state: NavigationSnapshot | None,
        status: str,
        connected: bool,
        gps_enabled: bool,
        acceleration_mode: str,
        controls: str | None = None,
    ) -> None:
        screen.erase()
        height, width = screen.getmaxyx()
        title_attr = curses.A_BOLD | (curses.color_pair(1) if curses.has_colors() else 0)
        addstr(screen, 0, 2, f"OpenRoadCode Navigation [{self._unit_system.value}]", title_attr)
        addstr(screen, 1, 0, "─" * max(0, width - 1))
        connection = "CONNECTED" if connected else "DISCONNECTED"
        connection_attr = curses.A_BOLD | (
            curses.color_pair(2 if connected else 3) if curses.has_colors() else 0
        )
        addstr(screen, 2, 2, connection, connection_attr)
        if state is not None and state.timestamp is not None:
            timestamp = getattr(state.timestamp, "strftime", lambda _fmt: "--:--:--")
            addstr(screen, 2, max(24, width - 24), f"Updated {timestamp('%H:%M:%S')}")
        fields = navigation_fields(state, gps_enabled, acceleration_mode, self._unit_system)
        two_columns = width >= 84
        rows_per_column = (len(fields) + 1) // 2 if two_columns else len(fields)
        column_width = width // 2 if two_columns else width
        for index, (label, value) in enumerate(fields):
            column_index = index // rows_per_column if two_columns else 0
            row = 4 + index % rows_per_column
            column = 2 + column_index * column_width
            addstr(screen, row, column, f"{label:<21}", curses.A_DIM)
            addstr(screen, row, column + 22, value, curses.A_BOLD)
        footer_row = min(height - 3, 5 + rows_per_column)
        addstr(screen, footer_row, 0, "─" * max(0, width - 1))
        addstr(screen, footer_row + 1, 2, status)
        controls = controls or f"q: quit   a: acceleration ({acceleration_mode})"
        addstr(screen, height - 1, max(2, width - len(controls) - 2), controls)
        screen.refresh()
