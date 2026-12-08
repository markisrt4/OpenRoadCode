# SPDX-License-Identifier: MIT

"""Rounded Tk backdrop for navigation drawers and popovers."""

import tkinter as tk
from collections.abc import Callable
from dataclasses import replace

from frontends.tk.screen_toolbar import SCREEN_TOOLBAR_FONT
from ui.theme.ui_theme import UiTheme

NAVIGATION_TOOLBAR_FONT = SCREEN_TOOLBAR_FONT


def navigation_rail_theme(parent: tk.Misc, ui: UiTheme) -> UiTheme:
    """Use the aircraft rail's navy palette when the application's theme is dark."""
    if max(parent.winfo_rgb(ui.background)) > 32767:
        return ui
    return replace(
        ui,
        surface="#07141f",
        surface_alt="#0b202d",
        border="#365466",
        text="#f1f5f9",
        text_muted="#a9c4d4",
        accent_primary="#00bfff",
        control_background="#152936",
        control_active="#12445b",
        control_text="#f1f5f9",
    )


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
            radius,
            1,
            right - radius,
            1,
            right,
            1,
            right,
            radius,
            right,
            bottom - radius,
            right,
            bottom,
            right - radius,
            bottom,
            radius,
            bottom,
            1,
            bottom,
            1,
            bottom - radius,
            1,
            radius,
            1,
            1,
            smooth=True,
            fill=ui.surface,
            outline=ui.accent_primary,
            width=2,
            tags="outline",
        )

    canvas.bind("<Configure>", lambda _event: repaint())
    return repaint
