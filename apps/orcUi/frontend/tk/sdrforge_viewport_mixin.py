# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Acquisition viewport controls for the native SDRForge presentation."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace


class SdrForgeViewportMixin:
    """! @brief Manage the visible RF window independently of listening frequency."""

    def _update_recenter_button(self) -> None:
        self._recenter_button.configure(text="CENTER", fg=self._theme.ui.text)

    def set_recenter_handler(self, handler) -> None:
        """! @brief Bind the semantic callback for centering receiver acquisition.
        @param self Instance of SdrForgeViewportMixin.
        @param handler Semantic request handler, or None where unbinding is supported.
        """
        self._on_recenter = handler

    def _toggle_recenter(self) -> None:
        if self._on_recenter is not None:
            self._on_recenter()
        if self._viewport is not None and self._frequency_hz:
            self._viewport = replace(
                self._viewport, center_hz=float(self._frequency_hz), recenter_on_tune=False
            )
            self._constrain_viewport()
            self._schedule_render()

    def set_recenter_on_tune(self, enabled: bool) -> None:
        """! @brief Set the viewport recentering policy.
        @param self Instance of SdrForgeViewportMixin.
        @param enabled Whether tuning should recenter the viewport.
        """
        self._recenter_on_tune = False
        if self._viewport is not None:
            self._viewport = replace(self._viewport, recenter_on_tune=False)
            self._constrain_viewport()
        self._update_recenter_button()
        self._schedule_render()

    def _constrain_viewport(self) -> None:
        """Keep the visible window entirely inside acquired RF bandwidth."""
        viewport = self._viewport
        if viewport is None or self._center_frequency_hz is None or not self._sample_rate_hz:
            return
        rate = float(self._sample_rate_hz)
        span = min(viewport.span_hz, rate)
        margin = (rate - span) / 2
        center = max(
            self._center_frequency_hz - margin,
            min(viewport.center_hz, self._center_frequency_hz + margin),
        )
        self._viewport = replace(viewport, center_hz=center, span_hz=span)

    def set_acquisition_pan_handler(self, handler) -> None:
        """! @brief Bind the callback that can retune acquisition during a spectrum pan.
        @param self Instance of SdrForgeViewportMixin.
        @param handler Semantic request handler, or None where unbinding is supported.
        """
        self._on_acquisition_pan = handler

    def pan_spectrum(self, fraction: float) -> None:
        """! @brief Shift the spectrum viewport and request retuning if needed.
        @param self Instance of SdrForgeViewportMixin.
        @param fraction Fraction of the available path or spectrum viewport.
        """
        if self._viewport is not None:
            self._recenter_on_tune = False
            self._update_recenter_button()
            target = self._viewport.pan(fraction)
            self._viewport = replace(target, recenter_on_tune=False)
            self._constrain_viewport()
            if target.center_hz != self._viewport.center_hz:
                handler = getattr(self, "_on_acquisition_pan", None)
                if handler is not None:
                    self._pending_viewport_center = target.center_hz
                    handler(round(target.center_hz))
            self._schedule_render()

    def zoom_spectrum(self, factor: float) -> None:
        """! @brief Scale the displayed spectrum within the current sample-rate span.
        @param self Instance of SdrForgeViewportMixin.
        @param factor Multiplicative amount by which to zoom the spectrum viewport.
        """
        if self._viewport is not None:
            self._viewport = self._viewport.zoom(
                factor, max_span_hz=float(self._sample_rate_hz or self._viewport.span_hz)
            )
            self._constrain_viewport()
            self._schedule_render()

    def _viewport_row(self, row: Sequence[float]) -> tuple[float, ...]:
        """Project source FFT values into the visible frequency window."""
        viewport = self._viewport
        if not row or viewport is None or not self._center_frequency_hz or not self._sample_rate_hz:
            return tuple(row)
        source_start = self._center_frequency_hz - self._sample_rate_hz / 2
        scale = len(row) / self._sample_rate_hz
        length = min(len(row), 512)
        return tuple(
            row[index] if 0 <= index < len(row) else 0.0
            for index in (
                min(
                    len(row) - 1,
                    max(
                        0,
                        int((viewport.frequency_at(i / max(1, length - 1)) - source_start) * scale),
                    ),
                )
                for i in range(length)
            )
        )
