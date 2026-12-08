# SPDX-License-Identifier: MIT

"""Rounded Tk backdrop for navigation drawers and popovers."""

import tkinter as tk
from collections.abc import Callable

from ui.theme.ui_theme import UiTheme


def draw_rail_backdrop(parent: tk.Misc, theme: Callable[[], UiTheme]) -> Callable[[], None]:
    """Place a backdrop behind the rail content and return its repaint callback."""
    canvas = tk.Canvas(parent, bd=0, highlightthickness=0)
    canvas.place(relwidth=1, relheight=1)

    def repaint() -> None:
        ui = theme()
        canvas.configure(bg=ui.background)
        canvas.delete("outline")
        right, bottom = canvas.winfo_width() - 2, canvas.winfo_height() - 2
        radius = min(14, right // 2, bottom // 2)
        if radius < 2:
            return
        canvas.create_polygon(
            radius, 1, right - radius, 1, right, 1,
            right, radius, right, bottom - radius, right, bottom,
            right - radius, bottom, radius, bottom, 1, bottom,
            1, bottom - radius, 1, radius, 1, 1,
            smooth=True, fill=ui.surface, outline=ui.accent_primary,
            width=2, tags="outline",
        )

    canvas.bind("<Configure>", lambda _event: repaint())
    return repaint
