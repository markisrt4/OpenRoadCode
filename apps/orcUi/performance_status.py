# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Summarize observed computing-unit health for persistent shell chrome."""

from __future__ import annotations

import time
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass

from ui.system_diagnostics import SystemDiagnosticsProviderIf, SystemDiagnosticsSnapshot


@dataclass(frozen=True, slots=True)
class PerformanceStatus:
    """! @brief Short text plus a semantic color; unknown data never implies failure."""

    text: str = "SYSTEM"
    tone: str = "text_muted"


def performance_status(
    sample: SystemDiagnosticsSnapshot, *, stale: bool = False
) -> PerformanceStatus:
    """! @brief Prioritize current resource pressure and observed sensor problems.
    @param sample Current system pressure and service diagnostics snapshot.
    @param stale Whether the diagnostic sample is older than its allowed freshness window.
    @return Display severity and reasons derived from the observed diagnostic pressures.
    """
    if stale or sample.sampled_at_unix_s is None:
        return PerformanceStatus()
    conditions = []
    for value in (
        sample.cpu_percent,
        sample.workload.cpu_capacity_percent,
        sample.memory_used_percent,
        sample.disk_used_percent,
    ):
        if value is not None and value >= 80:
            conditions.append(2 if value >= 95 else 1)
    headroom = sample.thermal_headroom_c
    if headroom is not None and headroom <= 10:
        conditions.append(2 if headroom <= 5 else 1)
    for sensor in sample.sensors:
        if sensor.state in {"invalid", "stale", "degraded"}:
            conditions.append(2 if sensor.state == "invalid" else 1)
    if any(service.state in {"dropping", "stopped"} for service in sample.services):
        conditions.append(2)
    if sample.battery.state == "available" and sample.battery.health not in {"GOOD", "UNKNOWN"}:
        conditions.append(
            2
            if sample.battery.health in {"OVERHEAT", "DEAD", "OVER_VOLTAGE", "UNSPECIFIED_FAILURE"}
            else 1
        )
    if conditions:
        return PerformanceStatus(tone="accent_danger" if max(conditions) == 2 else "accent_warning")
    if sample.workload.visibility != "visible":
        return PerformanceStatus()
    if any(
        value is None
        for value in (
            sample.workload.cpu_capacity_percent,
            sample.memory_used_percent,
            sample.disk_used_percent,
        )
    ):
        return PerformanceStatus()
    return PerformanceStatus(tone="accent_success")


class PerformanceStatusPresenter:
    """! @brief Refresh shell status from the existing cache without another sampler."""

    def __init__(
        self,
        host,
        provider: SystemDiagnosticsProviderIf,
        present: Callable[[PerformanceStatus], None],
        *,
        on_sample: Callable[[SystemDiagnosticsSnapshot], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """! @brief Bind the host scheduler, resource sampler, and presentation callbacks.
        @param self Instance of PerformanceStatusPresenter.
        @param host Local service host or address.
        @param provider Source of the latest diagnostic measurements.
        @param present Callback receiving a snapshot or notification for display.
        @param on_sample Receive a fresh diagnostic sample for the overlay.
        @param clock Clock callable used for sampling or timing the operation.
        """
        self._host = host
        self._provider = provider
        self._present = present
        self._on_sample = on_sample
        self._clock = clock
        self._active = False
        self._callback_id = None
        self._sample_time = None
        self._changed_at = 0.0

    def start(self) -> None:
        """! @brief Start one refresh loop on the Tk thread.
        @param self Instance of PerformanceStatusPresenter.
        """
        if self._active:
            return
        self._active = True
        self._sample_time = None
        self._changed_at = self._clock()
        self._refresh()

    def close(self) -> None:
        """! @brief Cancel the pending UI callback, tolerating an already closed host.
        @param self Instance of PerformanceStatusPresenter.
        """
        self._active = False
        if self._callback_id is not None:
            try:
                self._host.cancel_ui_callback(self._callback_id)
            except (RuntimeError, tk.TclError):
                pass
            self._callback_id = None

    def _refresh(self) -> None:
        self._callback_id = None
        if not self._active:
            return
        now = self._clock()
        try:
            sample = self._provider.snapshot()
            if sample.sampled_at_unix_s != self._sample_time:
                self._sample_time = sample.sampled_at_unix_s
                self._changed_at = now
            status = performance_status(sample, stale=now - self._changed_at > 3)
            if self._on_sample is not None:
                self._on_sample(sample)
        except Exception:
            status = PerformanceStatus()
        self._present(status)
        if self._active:
            self._callback_id = self._host.schedule_ui_callback(1000, self._refresh)
