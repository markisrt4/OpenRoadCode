# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Compact read-only presentation of the Android runtime and its services."""

import tkinter as tk

from ui.system_diagnostics import AndroidRuntimeSnapshot, AndroidServiceMetrics
from ui.theme import ThemeBundle
from ui.ui_widget import UiWidget


def _ready(value: bool | None) -> str:
    if value is None:
        return "Unknown"
    return "Ready" if value else "Unavailable"


def _metrics(name: str, metrics: AndroidServiceMetrics) -> str:
    memory = "—" if metrics.memory_bytes is None else f"{metrics.memory_bytes / 1024**2:.1f} MiB"
    cpu = "—" if metrics.cpu_seconds is None else f"{metrics.cpu_seconds:.2f} s"
    restarts = "—" if metrics.restarts is None else str(metrics.restarts)
    start = "—" if metrics.startup_seconds is None else f"{metrics.startup_seconds:.2f} s"
    return (
        f"{name}\n"
        f"Startup {start}   ·   Restarts {restarts}   ·   Memory {memory}   ·   CPU time {cpu}"
    )


class AndroidRuntimePanel(tk.Frame, UiWidget):
    """Present supplied Android health without reading the host or launching tools."""

    def __init__(self, parent: tk.Misc, *, theme: ThemeBundle) -> None:
        super().__init__(parent, bg=theme.ui.background)
        self._rows: list[tk.Label] = []
        for size in (16, 12, 12, 12, 12, 11):
            row = tk.Label(
                self,
                bg=theme.ui.background,
                fg=theme.ui.control_text,
                anchor="w",
                justify=tk.LEFT,
                font=("Sans", size),
                wraplength=740,
            )
            row.pack(fill=tk.X, padx=16, pady=(10, 0))
            self._rows.append(row)

    def render(self, state: AndroidRuntimeSnapshot) -> None:
        """Replace the rows using the latest cached runtime snapshot."""
        title = "Waydroid enabled" if state.enabled else "Waydroid disabled"
        if state.enabled and state.available is False:
            title += " · Runtime unavailable"
        rows = (
            title,
            f"User service  {state.runtime_state}   ·   "
            f"Container service  {state.container_state}",
            f"Compositor  {_ready(state.compositor_ready)}  ·  Android boot  "
            f"{_ready(state.android_ready)}  ·  ADB  {_ready(state.adb_ready)}\n"
            f"Location transport  {_ready(state.location_ready)}  ·  "
            f"Host audio socket  {_ready(state.audio_socket_ready)}",
            _metrics("ORC Waydroid user service", state.user_service),
            _metrics("Waydroid container service", state.container_service),
            state.detail,
        )
        for row, value in zip(self._rows, rows, strict=True):
            row.configure(text=value)
