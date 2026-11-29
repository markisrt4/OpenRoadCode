# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""Fixed-height touch targets with separate hover and selected colors."""

import tkinter as tk
from collections.abc import Callable
from typing import Any

from ui.theme.ui_theme import UiTheme
from ui.ui_widget import UiWidget


class TouchButton(tk.Frame, UiWidget):
    """Render a neutral button whose selected state stays visually distinct."""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], object] | None,
        ui: UiTheme,
        width: int | None = None,
    ) -> None:
        super().__init__(
            parent,
            bg=ui.control_background,
            height=50,
            **({"width": width} if width else {}),
        )
        self.pack_propagate(False)
        self._ui = ui
        self._selected = False
        self._hovered = False
        self._button = tk.Button(
            self,
            text=text,
            command=command if command is not None else "",
            relief=tk.FLAT,
            bg=ui.control_background,
            fg=ui.control_text,
            activebackground=ui.border,
            activeforeground=ui.text,
            disabledforeground=ui.text_muted,
            font=("Sans", 14, "bold"),
            padx=8,
            highlightthickness=0,
            bd=0,
            state=tk.NORMAL if command is not None else tk.DISABLED,
        )
        self._button.pack(fill=tk.BOTH, expand=True)
        self._button.bind("<Enter>", lambda _event: self._set_hover(True))
        self._button.bind("<Leave>", lambda _event: self._set_hover(False))

    def _set_hover(self, hovered: bool) -> None:
        self._hovered = hovered
        self._paint_background()

    def _paint_background(self) -> None:
        enabled = self._button.cget("state") != tk.DISABLED
        selected = self._selected and enabled
        if selected:
            background = self._ui.control_active
        elif self._hovered and enabled:
            background = self._ui.border
        else:
            background = self._ui.control_background
        self._button.configure(
            bg=background,
            activebackground=self._ui.control_active if selected else self._ui.border,
        )

    def configure_button(self, **options: Any) -> None:
        """Apply native Tk options and the independent selected appearance."""
        self._selected = bool(options.pop("selected", self._selected))
        self._button.configure(**options)
        self._paint_background()
