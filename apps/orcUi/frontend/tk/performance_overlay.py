# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Compact shell-owned performance HUD for touch displays."""

import tkinter as tk

from ui.system_diagnostics import SystemDiagnosticsSnapshot


def _pct(value):
    return "--" if value is None else f"{value:.0f}%"


class PerformanceOverlay:
    """! @brief Non-modal read-only HUD; the owner supplies cached snapshots."""

    def __init__(self, root: tk.Misc):
        """! @brief Construct an initially hidden diagnostics label on the Tk root.
        @param self Instance of PerformanceOverlay.
        @param root Tk root that owns the application window.
        """
        self._root = root
        self._label = tk.Label(
            root,
            text="",
            bg="#18202b",
            fg="#f5f7fb",
            font=("Sans", 11, "bold"),
            justify=tk.LEFT,
            padx=10,
            pady=6,
            relief=tk.SOLID,
            bd=1,
        )
        self._visible = False

    @property
    def visible(self):
        """! @brief Expose whether the performance label is displayed.
        @param self Instance of PerformanceOverlay.
        """
        return self._visible

    def set_visible(self, visible: bool):
        """! @brief Show or hide the label while retaining the most recent metrics.
        @param self Instance of PerformanceOverlay.
        @param visible True to show the bound surface.
        """
        self._visible = bool(visible)
        if self._visible:
            self._label.place(relx=1, x=-12, y=64, anchor="ne")
            self._label.lift()
        else:
            self._label.place_forget()

    def update(self, sample: SystemDiagnosticsSnapshot):
        """! @brief Format the latest resource usage snapshot in the overlay.
        @param self Instance of PerformanceOverlay.
        @param sample Current system pressure and service diagnostics snapshot.
        """
        self._label.configure(
            text=f"CPU  {_pct(sample.cpu_percent)}\n"
            f"GPU  {_pct(sample.gpu_percent)}\n"
            f"RAM  {_pct(sample.memory_used_percent)}"
        )

    def close(self):
        """! @brief Destroy the overlay label.
        @param self Instance of PerformanceOverlay.
        """
        self._label.destroy()
