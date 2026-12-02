# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Compose engine telemetry with navigation-owned road speed."""

from __future__ import annotations

from dataclasses import replace
from typing import cast

from controllers.automotive.obd2.obd2_diagnostics import Obd2DiagnosticsSnapshot

from controllers.automotive.vehicle_state import VehicleState
from controllers.automotive.vehicle_state_source_if import VehicleStateSourceIf
from ui.automotive.automotive_telemetry_profile import AutomotiveTelemetryProfile


class CompositeVehicleStateSource(VehicleStateSourceIf):
    """Combine an automotive engine source with a road-motion source."""

    def __init__(
        self,
        engine_source: VehicleStateSourceIf,
        motion_source: VehicleStateSourceIf,
    ) -> None:
        self._engine_source = engine_source
        self._motion_source = motion_source

    def connect(self) -> None:
        self._engine_source.connect()
        try:
            self._motion_source.connect()
        except Exception:
            self._engine_source.disconnect()
            raise

    def disconnect(self) -> None:
        try:
            self._motion_source.disconnect()
        finally:
            self._engine_source.disconnect()

    def set_telemetry_profile(self, profile: AutomotiveTelemetryProfile) -> None:
        """Forward telemetry-priority hints to the engine source when supported."""
        setter = getattr(self._engine_source, "set_telemetry_profile", None)
        if callable(setter):
            setter(profile)

    def scan_diagnostics(self, *, timeout_s: float = 10.0) -> Obd2DiagnosticsSnapshot:
        """Forward a scheduled scan to the engine source, never the motion source."""
        scanner = getattr(self._engine_source, "scan_diagnostics", None)
        if not callable(scanner):
            raise RuntimeError("Diagnostics unavailable for this engine source")
        return cast(Obd2DiagnosticsSnapshot, scanner(timeout_s=timeout_s))

    def read_state(self) -> VehicleState:
        engine = self._engine_source.read_state()
        motion = self._motion_source.read_state()
        return replace(
            engine,
            # Prefer ECU road speed when the engine source provides it. RPM
            # and PID 0x0D then share the same request path and clock, which
            # avoids pairing fresh RPM with an older GPS sample during rapid
            # acceleration. Navigation remains the fallback for sources that
            # do not provide vehicle speed.
            vehicle_speed_m_s=(
                engine.vehicle_speed_m_s
                if engine.vehicle_speed_m_s is not None
                else motion.vehicle_speed_m_s
            ),
        )
