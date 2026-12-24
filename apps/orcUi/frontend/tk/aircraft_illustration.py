# SPDX-License-Identifier: MIT
"""Draw a generic aircraft silhouette and vector instrument icons."""

import tkinter as tk

from ui.theme import UiTheme

from .aircraft_instruments import blend


def draw_aircraft(canvas: tk.Canvas, theme: UiTheme, x: float, y: float, scale: float) -> None:
    """Draw a generic planform at a specified location inside the header."""
    outline = (
        0,
        -34,
        4,
        -28,
        6,
        -10,
        35,
        8,
        35,
        14,
        7,
        5,
        6,
        21,
        15,
        28,
        15,
        32,
        0,
        27,
        -15,
        32,
        -15,
        28,
        -6,
        21,
        -7,
        5,
        -35,
        14,
        -35,
        8,
        -6,
        -10,
        -4,
        -28,
    )
    points = [(x if index % 2 == 0 else y) + number * scale for index, number in enumerate(outline)]
    canvas.create_polygon(
        *points,
        fill=blend(canvas, theme.surface, theme.accent_primary, 0.36),
        outline=theme.text_muted,
        width=1,
        tags="artwork",
    )
    canvas.create_line(
        x,
        y - 21 * scale,
        x,
        y + 22 * scale,
        fill=theme.text_muted,
        tags="artwork",
    )
