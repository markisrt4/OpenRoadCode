# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""! @brief Low-overhead rate measurement and display for the ECU dashboard."""

import time
import tkinter as tk

from ui import UiWidget
from ui.automotive.engine_visual_state import EngineUpdateRates

from .shell_metrics import FONT_SMALL


def format_fps(render_hz: float) -> str:
    """! @brief Format the compact engine-card frame-rate indicator.
    @param render_hz Rolling render rate in frames per second.
    @return Compact FPS label or the unavailable placeholder.
    """
    return f"{render_hz:.1f} FPS"


class RateCounter:
    """! @brief Count received vehicle updates and completed frames, not scheduled ticks."""

    def __init__(self, clock=time.monotonic):
        """! @brief Start the sampling interval using the supplied clock.
        @param self Instance of RateCounter.
        @param clock Clock callable used for sampling or timing the operation.
        """
        self._clock = clock
        self._start = clock()
        self._updates = 0
        self._frames = 0

    def record_update(self):
        """! @brief Count one incoming data update.
        @param self Instance of RateCounter.
        """
        self._updates += 1

    def record_frame(self):
        """! @brief Count one rendered frame.
        @param self Instance of RateCounter.
        """
        self._frames += 1

    def sample(self) -> EngineUpdateRates:
        """! @brief Calculate rates since the previous sample and begin a new interval.
        @param self Instance of RateCounter.
        @return Message update and rendered frame rates in events per second.
        """
        now = self._clock()
        elapsed = now - self._start
        if elapsed <= 0:
            return EngineUpdateRates()
        rates = EngineUpdateRates(self._updates / elapsed, self._frames / elapsed)
        self._start, self._updates, self._frames = now, 0, 0
        return rates


class EcuRateLabel(tk.Label, UiWidget):
    """! @brief Refresh once a second independently of animation's pause state."""

    def __init__(self, parent, *, counter, theme):
        """! @brief Attach a Tk label that periodically samples the ECU rate counter.
        @param self Instance of EcuRateLabel.
        @param parent Tk widget that owns the new child.
        @param counter Rate counter whose sample is displayed by the label.
        @param theme Current UI theme used for rendering.
        """
        super().__init__(
            parent,
            text="-- FPS",
            padx=4,
            pady=2,
            bg=theme.ui.surface,
            fg=theme.ui.text_muted,
            font=("Sans", FONT_SMALL),
        )
        self._counter = counter
        self._job = self.after(1000, self._tick)
        self.bind("<Configure>", lambda event: self.configure(wraplength=max(1, event.width - 8)))

    def _tick(self):
        rates = self._counter.sample()
        self.configure(text=format_fps(rates.render_hz))
        self._job = self.after(1000, self._tick)

    def destroy(self):
        """! @brief Cancel the rate-label update timer and destroy the label.
        @param self Instance of EcuRateLabel.
        """
        self.after_cancel(self._job)
        super().destroy()
