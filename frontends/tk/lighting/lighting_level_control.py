# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Draw a touch-friendly lighting level control without native scroll chrome."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from ui.ui_widget import UiWidget


class LightingLevelControl(tk.Canvas, UiWidget):
    """Render a percentage and emit requests from touch or keyboard input."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        background: str,
        track: str,
        accent: str,
        muted: str,
        change: Callable[[int], None],
    ) -> None:
        super().__init__(
            parent,
            height=36,
            width=132,
            bg=background,
            highlightthickness=1,
            highlightbackground=background,
            highlightcolor=accent,
        )
        self._track = track
        self._accent = accent
        self._muted = muted
        self._change = change
        self._value: int | None = None
        self._enabled = False
        self.bind("<Configure>", self._redraw)
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._point)
        self.bind("<Left>", lambda _event: self._step(-5))
        self.bind("<Right>", lambda _event: self._step(5))
        self.bind("<Home>", lambda _event: self._submit(0))
        self.bind("<End>", lambda _event: self._submit(100))

    def show_level(self, value: int | None, *, enabled: bool) -> None:
        """Present a supplied level without emitting a request."""
        if (value, enabled) != (self._value, self._enabled):
            self._value = value
            self._enabled = enabled
            self.configure(takefocus=enabled)
            self._redraw()

    def set_available(self, enabled: bool) -> None:
        """Change interaction availability while retaining the displayed level."""
        self.show_level(self._value, enabled=enabled)

    def _redraw(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        self.delete("level")
        left, right = self._track_ends()
        center = self.winfo_height() / 2
        self.create_line(
            left, center, right, center, fill=self._track, width=8, capstyle="round", tags="level"
        )
        if self._value is None:
            return
        point = left + (right - left) * self._value / 100
        color = self._accent if self._enabled else self._muted
        if point > left:
            self.create_line(
                left, center, point, center, fill=color, width=8, capstyle="round", tags="level"
            )
        self.create_oval(
            point - 8, center - 8, point + 8, center + 8, fill=color, outline="", tags="level"
        )

    def _track_ends(self) -> tuple[int, int]:
        return 12, max(13, self.winfo_width() - 13)

    def _press(self, event: tk.Event[tk.Misc]) -> None:
        if self._enabled:
            self.focus_set()
            self._point(event)

    def _point(self, event: tk.Event[tk.Misc]) -> None:
        left, right = self._track_ends()
        self._submit(round((event.x - left) * 100 / (right - left)))

    def _step(self, delta: int) -> None:
        self._submit((self._value or 0) + delta)

    def _submit(self, candidate: int) -> None:
        value = max(0, min(100, candidate))
        if self._enabled and value != self._value:
            self.show_level(value, enabled=True)
            self._change(value)
