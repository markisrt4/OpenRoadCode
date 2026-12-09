# SPDX-License-Identifier: MIT
"""! @brief Draw the generic aircraft illustration for the details rail."""

import tkinter as tk

from ui.theme import UiTheme


def draw_aircraft(canvas: tk.Canvas, theme: UiTheme) -> None:
    """! @brief Replace the canvas content with an aircraft illustration scaled to its bounds.
    @param canvas Tk canvas whose drawing content is updated.
    @param theme Current UI theme used for rendering.
    """
    canvas.delete("all")
    width = canvas.winfo_width()
    height = canvas.winfo_height()
    if width < 40:
        return
    scale = min(width / 280, height / 100)

    def points(*coords: float) -> list[float]:
        return [
            (width / 2 if index % 2 == 0 else height / 2) + value * scale
            for index, value in enumerate(coords)
        ]

    for offset in (-35, -15, 5, 25):
        canvas.create_line(*points(-135, offset, 135, offset), fill=theme.border)
    canvas.create_polygon(
        *points(
            -105,
            7,
            -70,
            -5,
            -12,
            -9,
            -48,
            -40,
            -32,
            -43,
            24,
            -11,
            83,
            -8,
            111,
            0,
            120,
            8,
            95,
            14,
            25,
            15,
            -30,
            43,
            -49,
            40,
            -14,
            15,
            -72,
            17,
            -105,
            24,
            -115,
            20,
            -92,
            9,
            -117,
            -15,
            -106,
            -17,
        ),
        fill="#a8bac8",
        outline="#e0eaf0",
        width=1,
    )
    canvas.create_line(*points(-70, 6, 99, 6), fill="#526b80", width=2)
    canvas.create_polygon(*points(83, -5, 103, 0, 93, 4, 77, 1), fill="#203a50")
    canvas.create_text(
        8,
        height - 7,
        anchor="sw",
        text="GENERIC AIRCRAFT",
        fill=theme.text_muted,
        font=("TkDefaultFont", 8),
    )
