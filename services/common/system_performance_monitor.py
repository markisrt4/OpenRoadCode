# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Sample host performance independently of HTTP clients and UI refreshes."""

from __future__ import annotations

import http.client
import json
import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, replace

from common.logging.structured import event, operation
from controllers.system.calendar_health_sampler import sample_calendar_health
from controllers.system.orc_process_sampler import OrcProcessSampler
from controllers.system.service_socket_sampler import ServiceSocketSampler
from controllers.system.system_diagnostics_controller import SystemDiagnosticsController
from services.common.network_usb_inventory import collect_inventory
from services.common.sensor_health_monitor import SensorHealthMonitor
from services.common.termux_battery_monitor import TermuxBatteryMonitor
from ui.navigation.cesium_render_diagnostics import CesiumRenderDiagnostics
from ui.system_diagnostics import OrcWorkloadSnapshot, SystemDiagnosticsSnapshot

LOGGER = logging.getLogger("runtime.performance")


def sample_sdr_rest_health() -> str:
    """Read the local SDRForge health endpoint without changing receiver state."""
    connection = http.client.HTTPConnection("127.0.0.1", 5570, timeout=0.25)
    try:
        connection.request("GET", "/v1/health")
        with connection.getresponse() as response:
            if response.status != 200:
                return "unhealthy"
            body = response.read(4097)
            if len(body) > 4096:
                return "unhealthy"
            payload = json.loads(body)
            if isinstance(payload, dict) and payload.get("status") == "ok":
                return "healthy"
            return "unhealthy"
    except (OSError, http.client.HTTPException):
        return "unreachable"
    except ValueError:
        return "unhealthy"
    finally:
        connection.close()


class SystemPerformanceMonitor:
    """Own one sampler, a bounded history, and a read-only snapshot cache."""

    def __init__(
        self,
        controller: SystemDiagnosticsController | None = None,
        *,
        interval_seconds: float = 1.0,
        history_samples: int = 120,
        process_sampler: OrcProcessSampler | None = None,
        sensor_monitor: SensorHealthMonitor | None = None,
        service_sampler: ServiceSocketSampler | None = None,
        battery_monitor: TermuxBatteryMonitor | None = None,
        cesium_diagnostics: Callable[[], CesiumRenderDiagnostics | None] | None = None,
    ) -> None:
        if interval_seconds <= 0 or history_samples <= 0:
            raise ValueError("Sampling interval and history size must be positive")
        self._cesium_diagnostics = cesium_diagnostics
        self._controller = controller or SystemDiagnosticsController()
        self._process_sampler = process_sampler or OrcProcessSampler()
        self._service_sampler = service_sampler or ServiceSocketSampler()
        self._battery_monitor = battery_monitor or TermuxBatteryMonitor()
        self._sensor_monitor = sensor_monitor or SensorHealthMonitor()
        self._interval = interval_seconds
        self._history: deque[SystemDiagnosticsSnapshot] = deque(maxlen=history_samples)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._sample_monotonic: float | None = None
        self._error: str | None = None
        self._failures: dict[str, str] = {}
        self._operation_id: str | None = None
        self._inventory: dict = {}
        self._inventory_last = 0.0
        self._sdr_rest_health: str | None = None
        self._sdr_rest_sample_at = float("-inf")

    def start(self) -> None:
        """Start sampling in a worker; never perform firmware calls on the UI thread."""
        if self._thread is not None:
            return
        with operation() as operation_id:
            self._operation_id = operation_id
        self._failures.clear()
        self._stop.clear()
        try:
            self._sensor_monitor.start()
            self._battery_monitor.start()
            self._thread = threading.Thread(target=self._run, name="orc-performance", daemon=True)
            self._thread.start()
        except Exception as error:
            self._observe_failure("worker", error)
            self._thread = None
            self._sensor_monitor.close()
            self._battery_monitor.close()
            raise
        event(
            LOGGER,
            logging.INFO,
            "sampler.started",
            "Performance sampler started",
            operation_id=self._operation_id,
        )

    def close(self) -> None:
        """Stop the owned worker before releasing its sampler."""
        self._stop.set()
        running = self._thread is not None
        if self._thread is not None:
            self._thread.join()
            self._thread = None
        self._sensor_monitor.close()
        self._battery_monitor.close()
        if running:
            event(
                LOGGER,
                logging.INFO,
                "sampler.stopped",
                "Performance sampler stopped",
                operation_id=self._operation_id,
            )

    def snapshot(self) -> SystemDiagnosticsSnapshot:
        """Return the cached sample immediately, or an empty sample during warmup."""
        with self._lock:
            return self._history[-1] if self._history else SystemDiagnosticsSnapshot()

    def history(self) -> tuple[SystemDiagnosticsSnapshot, ...]:
        """Return samples in acquisition order for local trend views."""
        with self._lock:
            return tuple(self._history)

    def payload(self) -> dict[str, object]:
        """Return versioned SI telemetry and two minutes of bounded history."""
        with self._lock:
            history = tuple(self._history)
            age = (
                None
                if self._sample_monotonic is None
                else time.monotonic() - self._sample_monotonic
            )
            error = self._error
        return {
            "version": 1,
            "sample_interval_seconds": self._interval,
            "sample_age_seconds": age,
            "error": error,
            "snapshot": _wire_snapshot(history[-1]) if history else None,
            "history": [
                {
                    "sampled_at_unix_s": sample.sampled_at_unix_s,
                    "cpu_percent": sample.cpu_percent,
                    "process_cpu_percent": sample.process_cpu_percent,
                    "orc_cpu_percent": sample.workload.cpu_percent,
                    "orc_rss_bytes": sample.workload.rss_bytes,
                    "memory_used_percent": sample.memory_used_percent,
                    "temperature_c": sample.temperature_c,
                }
                for sample in history
            ],
        }

    def _run(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                sample = self._controller.snapshot()
                try:
                    workload = self._process_sampler.sample()
                except Exception as error:
                    self._observe_failure("process", error)
                    workload = OrcWorkloadSnapshot(
                        visibility="unavailable", detail=type(error).__name__
                    )
                else:
                    self._observe_failure("process")
                try:
                    services = self._service_sampler.sample(workload)
                    service_status = self._service_sampler.status
                except Exception as error:
                    self._observe_failure("services", error)
                    services = ()
                    service_status = f"unavailable ({type(error).__name__})"
                else:
                    self._observe_failure("services")
                if started - self._inventory_last >= 10:
                    try:
                        self._inventory = collect_inventory()
                    except Exception as error:
                        self._observe_failure("inventory", error)
                        self._inventory = {
                            "networks_status": "unavailable",
                            "networks": [],
                            "usb_sysfs": {"status": "unavailable", "devices": []},
                        }
                    self._inventory_last = started
                if started - self._sdr_rest_sample_at >= 5:
                    self._sdr_rest_health = sample_sdr_rest_health()
                    self._sdr_rest_sample_at = started
                cesium = None
                if self._cesium_diagnostics is not None:
                    try:
                        cesium = self._cesium_diagnostics()
                    except Exception as error:
                        self._observe_failure("cesium", error)
                    else:
                        self._observe_failure("cesium")
                sample = replace(
                    sample,
                    cesium_render=cesium,
                    network_usb=self._inventory,
                    calendar_health=sample_calendar_health(),
                    sdr_rest_health=self._sdr_rest_health,
                    workload=workload,
                    sensors=self._sensor_monitor.snapshots(),
                    sensor_monitor_status=self._sensor_monitor.status,
                    services=services,
                    service_monitor_status=service_status,
                    battery=self._battery_monitor.snapshot(),
                )
            except Exception as error:
                self._observe_failure("host", error)
                with self._lock:
                    self._error = type(error).__name__
            else:
                self._observe_failure("host")
                with self._lock:
                    self._history.append(sample)
                    self._sample_monotonic = time.monotonic()
                    self._error = None
            self._stop.wait(max(0.0, self._interval - (time.monotonic() - started)))

    def _observe_failure(self, sampler: str, error: Exception | None = None) -> None:
        """Report degradation/recovery once without retaining telemetry or error text."""
        previous = self._failures.get(sampler)
        fields = {"operation_id": self._operation_id} if self._operation_id else {}
        if error is None:
            if previous is not None:
                del self._failures[sampler]
                event(
                    LOGGER,
                    logging.INFO,
                    "sampler.recovered",
                    "Performance sampling recovered",
                    sampler=sampler,
                    **fields,
                )
            return
        exception_type = type(error).__name__
        self._failures[sampler] = exception_type
        if previous != exception_type:
            event(
                LOGGER,
                logging.WARNING,
                "sampler.failed",
                "Performance sampling failed",
                sampler=sampler,
                exception_type=exception_type,
                **fields,
            )


def _wire_snapshot(snapshot: SystemDiagnosticsSnapshot) -> dict[str, object]:
    """Convert the recovered presentation contract's MiB/GiB/MHz to SI units."""
    values = asdict(snapshot)
    for name in (
        "memory_available_mb",
        "memory_used_mb",
        "memory_total_mb",
        "swap_used_mb",
        "swap_total_mb",
    ):
        value = values.pop(name)
        values[name.removesuffix("_mb") + "_bytes"] = (
            None if value is None else round(value * 1024**2)
        )
    for name in ("disk_free_gb", "disk_total_gb"):
        value = values.pop(name)
        values[name.removesuffix("_gb") + "_bytes"] = (
            None if value is None else round(value * 1024**3)
        )
    frequency = values.pop("cpu_frequency_mhz")
    values["cpu_frequency_hz"] = None if frequency is None else frequency * 1_000_000
    return values
