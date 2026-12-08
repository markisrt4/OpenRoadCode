# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Touch selection with explicit browse and apply actions."""

import tkinter as tk
from collections.abc import Callable
from typing import Literal

from ui.lighting import LightingOption
from ui.ui_widget import UiWidget


class LightingOptionPicker(tk.Frame, UiWidget):
    """Browse available options without sending commands until Apply."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        background: str,
        foreground: str,
        muted: str,
        font: str,
        button: Callable[[tk.Misc, str, Callable[[], None]], tk.Button],
        apply: Callable[[int], None],
    ) -> None:
        super().__init__(parent, bg=background)
        self._apply = apply
        self._choices: tuple[LightingOption, ...] = ()
        self._selected: int | None = None
        self._index = 0
        self._enabled = False
        self._previous = button(self, "‹", lambda: self._move(-1))
        self._next = button(self, "›", lambda: self._move(1))
        self._previous.configure(width=3, font=(font, 15, "bold"))
        self._next.configure(width=3, font=(font, 15, "bold"))
        self._choice = tk.Label(
            self, bg=background, fg=foreground, font=(font, 13, "bold"), wraplength=170
        )
        self._position = tk.Label(self, bg=background, fg=muted, font=(font, 9))
        self._choose = button(self, "Apply", self._submit)
        self._previous.grid(row=0, column=0, rowspan=2, sticky="ns", padx=(0, 4))
        self._choice.grid(row=0, column=1, sticky="sew")
        self._position.grid(row=1, column=1, sticky="new")
        self._next.grid(row=0, column=2, rowspan=2, sticky="ns", padx=(4, 0))
        self._choose.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(5, 0))
        self.columnconfigure(1, weight=1)

    def update_options(
        self, options: tuple[LightingOption, ...], selected: int | None, *, enabled: bool
    ) -> None:
        """Synchronize a selection without discarding unrelated browsing."""
        if options != self._choices or selected != self._selected:
            self._choices = options
            self._selected = selected
            self._index = next(
                (index for index, option in enumerate(options) if option.identifier == selected),
                0,
            )
        self._enabled = enabled
        self._render()

    def _move(self, step: int) -> None:
        if self._enabled and self._choices:
            self._index = (self._index + step) % len(self._choices)
            self._render()

    def _submit(self) -> None:
        if self._enabled and self._choices:
            self._apply(self._choices[self._index].identifier)

    def _render(self) -> None:
        choice = self._choices[self._index].label if self._choices else "Unavailable"
        self._choice.configure(text=choice)
        if self._choices:
            active = self._choices[self._index].identifier == self._selected
            position = f"{self._index + 1} of {len(self._choices)}"
            self._position.configure(text=f"{position} · Active" if active else position)
        else:
            self._position.configure(text="")
        self._choose.configure(state="normal" if self._enabled and self._choices else "disabled")
        navigation: Literal["normal", "disabled"] = (
            "normal" if self._enabled and len(self._choices) > 1 else "disabled"
        )
        self._previous.configure(state=navigation)
        self._next.configure(state=navigation)
