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
        self._choose = button(self, "Unavailable", self._submit)
        self._choose.configure(wraplength=170)
        self._previous.grid(row=0, column=0, sticky="ns", padx=(0, 6))
        self._choose.grid(row=0, column=1, sticky="nsew")
        self._next.grid(row=0, column=2, sticky="ns", padx=(6, 0))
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
        self._choose.configure(
            text=choice if not self._enabled else f"Apply · {choice}",
            state="normal" if self._enabled and self._choices else "disabled",
        )
        navigation: Literal["normal", "disabled"] = (
            "normal" if self._enabled and len(self._choices) > 1 else "disabled"
        )
        self._previous.configure(state=navigation)
        self._next.configure(state=navigation)
