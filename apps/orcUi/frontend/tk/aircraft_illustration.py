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


def draw_instrument_icon(canvas: tk.Canvas, index: int, color: str) -> None:
    paths = (
        ((0, 13, 4, 6, 7, 10, 11, 2, 16, 13, 0, 13),),
        ((0, 12, 2, 6, 8, 3, 14, 6, 16, 12), (8, 12, 12, 7)),
        ((3, 13, 7, 2, 15, 6, 3, 13),),
        ((8, 1, 8, 14), (4, 5, 8, 1, 12, 5), (4, 10, 8, 14, 12, 10)),
        ((1, 8, 15, 8), (5, 4, 1, 8, 5, 12), (11, 4, 15, 8, 11, 12)),
        (
            (8, 1, 14, 4, 16, 8, 13, 13, 8, 15, 3, 13, 0, 8, 3, 3, 8, 1),
            (5, 11, 8, 5, 11, 5, 8, 11, 5, 11),
        ),
    )
    for path in paths[index]:
        coords = [number + (10 if i % 2 == 0 else 6) for i, number in enumerate(path)]
        canvas.create_line(*coords, fill=color, width=1.4)
