# SPDX-License-Identifier: MIT

"""Shared dimensions and button styles for ORC's screen toolbars."""

import tkinter as tk
from collections.abc import Callable
from tkinter import font as tkfont
from typing import TypedDict

from frontends.tk.gradient import gradient_shades
from ui.theme.ui_theme import UiTheme
from ui.ui_widget import UiWidget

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


class ToolbarButton(tk.Button, UiWidget):
    """Keep Tk button input and focus behavior with a theme-painted face."""

    def __init__(
        self,
        parent: tk.Misc,
        ui: UiTheme,
        text: str,
        command: Callable[[], object],
        *,
        minimum_chars: int = 0,
    ) -> None:
        super().__init__(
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
        self._minimum_chars = minimum_chars
        self._hovered = False
        self._face_key: tuple[int, int, str] | None = None
        self._face: tk.PhotoImage | None = tk.PhotoImage(master=self, width=1, height=1)
        super().configure(image=self._face, compound=tk.CENTER)
        self._size_label()
        self.bind("<Configure>", lambda _event: self._paint_face(), add="+")
        self.bind("<Enter>", lambda _event: self._set_hover(True), add="+")
        self.bind("<Leave>", lambda _event: self._set_hover(False), add="+")
        self.bind("<Destroy>", lambda _event: self._release_face(), add="+")

    def configure(self, cnf=None, **kwargs):
        result = super().configure(cnf, **kwargs)
        options = kwargs.keys() | (cnf.keys() if isinstance(cnf, dict) else set())
        if options & {"text", "font"}:
            self._size_label()
        if options & {"bg", "background", "activebackground", "state"}:
            self._paint_face()
        return result

    config = configure

    def _size_label(self) -> None:
        font = tkfont.Font(root=self, font=self.cget("font"))
        width = max(font.measure(self.cget("text")), self._minimum_chars * font.measure("0"))
        super().configure(width=width, height=font.metrics("linespace"))

    def _set_hover(self, hovered: bool) -> None:
        self._hovered = hovered
        self._paint_face()

    def _paint_face(self) -> None:
        if self._face is None:
            return
        inset = int(self.cget("highlightthickness")) + int(self.cget("bd"))
        width, height = self.winfo_width() - 2 * inset, self.winfo_height() - 2 * inset
        if width < 2 or height < 2:
            return
        active = self._hovered and self.cget("state") != tk.DISABLED
        base = self.cget("activebackground" if active else "bg")
        key = (width, height, base)
        if key == self._face_key:
            return
        self._face_key = key
        self._face.configure(width=width, height=height)
        for index, shade in enumerate(gradient_shades(self.winfo_rgb(base))):
            top, bottom = height * index // 16, height * (index + 1) // 16
            if top < bottom:
                self._face.put(shade, to=(0, top, width, bottom))

    def _release_face(self) -> None:
        self._face = None


def toolbar_button(
    parent: tk.Misc,
    ui: UiTheme,
    text: str,
    command: Callable[[], object],
    *,
    minimum_chars: int = 0,
) -> ToolbarButton:
    return ToolbarButton(parent, ui, text, command, minimum_chars=minimum_chars)
