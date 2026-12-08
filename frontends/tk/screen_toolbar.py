# SPDX-License-Identifier: MIT

"""Shared dimensions and button styles for ORC's screen toolbars."""

import tkinter as tk
from collections.abc import Callable
from typing import TypedDict

from ui.theme.ui_theme import UiTheme

SCREEN_TOOLBAR_HEIGHT = 48
SCREEN_TOOLBAR_FONT = ("Sans", 10, "bold")


class ToolbarButtonColors(TypedDict):
    bg: str
    fg: str
    activebackground: str
    activeforeground: str
    highlightbackground: str
    highlightcolor: str


def toolbar_button_colors(ui: UiTheme, *, selected: bool = False) -> ToolbarButtonColors:
    return {
        "bg": ui.control_active if selected else ui.control_background,
        "fg": ui.control_text,
        "activebackground": ui.control_active,
        "activeforeground": ui.control_text,
        "highlightbackground": ui.accent_primary if selected else ui.border,
        "highlightcolor": ui.accent_primary,
    }


def toolbar_button(
    parent: tk.Misc, ui: UiTheme, text: str, command: Callable[[], object]
) -> tk.Button:
    """Create a native button with the common toolbar typography and focus edge."""
    return tk.Button(
        parent,
        text=text,
        command=command,
        font=SCREEN_TOOLBAR_FONT,
        relief=tk.FLAT,
        bd=0,
        highlightthickness=1,
        padx=8,
        pady=5,
        cursor="hand2",
        **toolbar_button_colors(ui),
    )
