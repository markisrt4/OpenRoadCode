# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from __future__ import annotations

import logging
import math
import threading
import time
from datetime import datetime
from typing import TypeVar

from common.logging.structured import current_operation, event, operation
from controllers.automotive.obd2.obd2_diagnostics import (
    Obd2DiagnosticsScanner, Obd2DiagnosticsScanSession, Obd2DiagnosticsSnapshot,
)
from controllers.automotive.obd2.obd2_poll_scheduler import (
    Obd2PollingProfile,
    Obd2PollScheduler,
    TelemetryDecoder,
)
from controllers.automotive.vehicle_state import VehicleState
from controllers.automotive.vehicle_state_source_if import VehicleStateSourceIf
from protocols.obd2 import Obd2AdapterIf, Obd2CommandError, Obd2Error, Obd2Request
from protocols.obd2.obd_pid_decoder import ObdPidDecoder
from protocols.obd2.obd_pids import (
    AbsoluteEngineLoadPid,
    AcceleratorPedalPositionPid,
    ActualEngineTorquePid,
    BarometricPressurePid,
    CommandedEquivalenceRatioPid,
    CommandedThrottleActuatorPid,
    ControlModuleVoltagePid,
    CoolantTempPid,
    EngineFuelRatePid,
    EngineLoadPid,
    EngineRpmPid,
    FuelLevelPid,
    FuelRailGaugePressurePid,
    FuelSystemStatusPid,
    IgnitionTimingAdvancePid,
    IntakeAirTempPid,
    IntakeManifoldPressurePid,
    LongTermFuelTrimBank1Pid,
    MassAirFlowPid,
    OxygenSensor1EquivalenceRatioPid,
    ReferenceEngineTorquePid,
    ShortTermFuelTrimBank1Pid,
    ThrottlePositionPid,
    VehicleSpeedPid,
)
from ui.automotive.automotive_telemetry_profile import AutomotiveTelemetryProfile

T = TypeVar("T")
LOGGER = logging.getLogger("automotive.obd")


class Obd2Manager(VehicleStateSourceIf):
    """Poll OBD-II PIDs and assemble SI-normalized vehicle snapshots."""

    def __init__(self, adapter: Obd2AdapterIf) -> None:
        self._adapter = adapter
        self._supported_pids: set[int] | None = None
        self._polling_profile = Obd2PollingProfile.BACKGROUND
        self._scheduler: Obd2PollScheduler | None = None
        self._diagnostics_condition = threading.Condition()
        self._diagnostics_waiter = False
        self._diagnostics_yield = False
        self._diagnostics_session: Obd2DiagnosticsScanSession | None = None
        self._diagnostics_result: Obd2DiagnosticsSnapshot | None = None
        self._diagnostics_error: Exception | None = None

        self._actual_torque_pid = ActualEngineTorquePid()
        self._reference_torque_pid = ReferenceEngineTorquePid()
        self._actual_torque_pct: float | None = None
        self._reference_torque_nm: float | None = None
        self._torque_sample_time: float | None = None
        self._rpm_sample_time: float | None = None
        self._rpm_pid = EngineRpmPid()
        self._vehicle_speed_pid = VehicleSpeedPid()
        self._map_pid = IntakeManifoldPressurePid()
        self._baro_pid = BarometricPressurePid()
        self._throttle_pid = ThrottlePositionPid()
        self._commanded_throttle_pid = CommandedThrottleActuatorPid()
        self._accelerator_pedal_pid = AcceleratorPedalPositionPid()
        self._engine_load_pid = EngineLoadPid()
        self._absolute_engine_load_pid = AbsoluteEngineLoadPid()
        self._fuel_system_status_pid = FuelSystemStatusPid()
        self._short_term_fuel_trim_pid = ShortTermFuelTrimBank1Pid()
        self._long_term_fuel_trim_pid = LongTermFuelTrimBank1Pid()
        self._ignition_timing_pid = IgnitionTimingAdvancePid()
        self._fuel_rail_pressure_pid = FuelRailGaugePressurePid()
        self._measured_equivalence_ratio_pid = OxygenSensor1EquivalenceRatioPid()
        self._coolant_pid = CoolantTempPid()
        self._intake_temp_pid = IntakeAirTempPid()
        self._maf_pid = MassAirFlowPid()
        self._fuel_level_pid = FuelLevelPid()
        self._equivalence_ratio_pid = CommandedEquivalenceRatioPid()
        self._fuel_rate_pid = EngineFuelRatePid()
        self._voltage_pid = ControlModuleVoltagePid()

        self._rpm: float | None = None
        self._vehicle_speed_kph: float | None = None
        self._map_kpa: float | None = None
        self._throttle_pct: float | None = None
        self._commanded_throttle_pct: float | None = None
        self._accelerator_pedal_pct: float | None = None
        self._engine_load_pct: float | None = None
        self._absolute_engine_load_pct: float | None = None
        self._fuel_system_status_1: int | None = None
        self._fuel_system_status_2: int | None = None
        self._short_term_fuel_trim_pct: float | None = None
        self._long_term_fuel_trim_pct: float | None = None
        self._ignition_timing_advance_deg: float | None = None
        self._fuel_rail_pressure_kpa: float | None = None
        self._measured_equivalence_ratio: float | None = None
        self._commanded_equivalence_ratio: float | None = None
        self._fuel_rate_lph: float | None = None
        self._baro_kpa: float | None = None
        self._maf_gps: float | None = None
        self._coolant_temp_c: float | None = None
        self._intake_temp_c: float | None = None
        self._fuel_level_pct: float | None = None
        self._control_voltage: float | None = None

    def connect(self) -> None:
        with operation(current_operation()):
            self._adapter.connect()
            self._supported_pids = self._discover_supported_pids()
            self._scheduler = self._create_scheduler()
            event(
                LOGGER,
                logging.INFO,
                "pids.discovered",
                "OBD capability discovery completed",
                discovery_available=self._supported_pids is not None,
                supported_pid_count=(
                    None if self._supported_pids is None else len(self._supported_pids)
                ),
            )

    def disconnect(self) -> None:
        try:
            self._adapter.disconnect()
        finally:
            self._cancel_diagnostics()

    def _cancel_diagnostics(self) -> None:
        with self._diagnostics_condition:
            self._diagnostics_error = RuntimeError("OBD adapter disconnected")
            self._diagnostics_session = None
            self._diagnostics_condition.notify_all()

    def scan_diagnostics(self, *, timeout_s: float = 10.0) -> Obd2DiagnosticsSnapshot:
        """Queue a scan into the normal OBD request budget and await its result."""
        if not math.isfinite(timeout_s) or timeout_s <= 0.0:
            raise ValueError("timeout_s must be finite and positive")
        with self._diagnostics_condition:
            if self._diagnostics_waiter:
                raise RuntimeError("A vehicle diagnostic scan is already active")
            if not self._adapter.is_connected:
                raise RuntimeError("OBD adapter is disconnected")
            self._diagnostics_waiter = True
            session = Obd2DiagnosticsScanner.create_session()
            self._diagnostics_session = session
            self._diagnostics_yield = False
            self._diagnostics_result = None
            self._diagnostics_error = None
            try:
                completed = self._diagnostics_condition.wait_for(
                    lambda: self._diagnostics_session is not session,
                    timeout=timeout_s,
                )
                if not completed:
                    self._diagnostics_session = None
                    raise TimeoutError("Vehicle diagnostic scan timed out")
                if self._diagnostics_error is not None:
                    raise RuntimeError(str(self._diagnostics_error)) from self._diagnostics_error
                if self._diagnostics_result is None:
                    raise RuntimeError("Vehicle diagnostic scan was cancelled")
                return self._diagnostics_result
            finally:
                self._diagnostics_waiter = False


    @property
    def polling_profile(self) -> Obd2PollingProfile:
        return self._polling_profile

    def set_polling_profile(self, profile: Obd2PollingProfile) -> None:
        """Apply an OBD-specific polling profile without changing request rate."""
        previous = self._polling_profile
        self._polling_profile = profile
        if self._scheduler is not None:
            self._scheduler.set_profile(profile)
        if previous != profile:
            event(
                LOGGER,
                logging.INFO,
                "polling.profile_changed",
                "OBD polling profile changed",
                previous_profile=previous.value,
                profile=profile.value,
            )

    def set_telemetry_profile(self, profile: AutomotiveTelemetryProfile) -> None:
        """Apply a domain-level telemetry-priority hint."""
        self.set_polling_profile(Obd2PollingProfile(profile.value))

    @property
    def supported_pids(self) -> frozenset[int] | None:
        """Return the Mode 01 PID set discovered at connect time."""
        return None if self._supported_pids is None else frozenset(self._supported_pids)

    def read_state(self) -> VehicleState:
        """Perform at most one physical PID request and return cached state."""
        scheduler = self._scheduler
        if scheduler is None:
            scheduler = self._create_scheduler()
            self._scheduler = scheduler

        if not self._advance_diagnostics():
            decoder = scheduler.next_decoder()
            if decoder is not None:
                self._update_cached_value(decoder)

        return VehicleState(
            timestamp=datetime.now(),
            engine_speed_rad_s=self._rpm_to_rad_s(self._rpm),
            vehicle_speed_m_s=self._kph_to_mps(self._vehicle_speed_kph),
            throttle_position=self._percent_to_fraction(self._throttle_pct),
            commanded_throttle_position=self._percent_to_fraction(self._commanded_throttle_pct),
            accelerator_pedal_position=self._percent_to_fraction(self._accelerator_pedal_pct),
            engine_load=self._percent_to_fraction(self._engine_load_pct),
            absolute_engine_load=self._percent_to_fraction(self._absolute_engine_load_pct),
            fuel_system_status_1=self._fuel_system_status_1,
            fuel_system_status_2=self._fuel_system_status_2,
            short_term_fuel_trim_bank1=self._percent_to_fraction(self._short_term_fuel_trim_pct),
            long_term_fuel_trim_bank1=self._percent_to_fraction(self._long_term_fuel_trim_pct),
            ignition_timing_advance_deg=self._ignition_timing_advance_deg,
            intake_manifold_pressure_pa=self._kpa_to_pa(self._map_kpa),
            barometric_pressure_pa=self._kpa_to_pa(self._baro_kpa),
            boost_pressure_pa=self._calculate_boost_pa(
                self._map_kpa,
                self._baro_kpa,
            ),
            mass_air_flow_kg_s=self._gps_to_kg_s(self._maf_gps),
            coolant_temperature_k=self._celsius_to_kelvin(self._coolant_temp_c),
            intake_air_temperature_k=self._celsius_to_kelvin(self._intake_temp_c),
            fuel_level=self._percent_to_fraction(self._fuel_level_pct),
            fuel_rail_pressure_pa=self._kpa_to_pa(self._fuel_rail_pressure_kpa),
            commanded_equivalence_ratio=self._commanded_equivalence_ratio,
            measured_equivalence_ratio=self._measured_equivalence_ratio,
            engine_fuel_rate_m3_s=self._lph_to_m3_s(self._fuel_rate_lph),
            control_voltage_v=self._control_voltage,
            actual_engine_torque_ratio=self._current_torque_ratio(),
            reference_engine_torque_nm=self._reference_torque_nm,
        )

    def _advance_diagnostics(self) -> bool:
        with self._diagnostics_condition:
            if self._diagnostics_yield:
                self._diagnostics_yield = False
                return False
            session = self._diagnostics_session
            request = None if session is None else session.next_request
        if session is None or request is None:
            return False
        try:
            responses = self._adapter.request(request)
        except Obd2CommandError:
            responses = ()
        except Exception as exc:
            with self._diagnostics_condition:
                if self._diagnostics_session is session:
                    self._diagnostics_error = exc
                    self._diagnostics_session = None
                    self._diagnostics_condition.notify_all()
            raise
        with self._diagnostics_condition:
            if self._diagnostics_session is not session:
                return True
            session.accept(responses)
            self._diagnostics_yield = True
            if session.complete:
                self._diagnostics_result = session.snapshot()
                self._diagnostics_session = None
                self._diagnostics_condition.notify_all()
        return True

    def _current_torque_ratio(self) -> float | None:
        # Do not keep presenting an old instantaneous output after polling stalls.
        now = time.monotonic()
        if (
            self._actual_torque_pct is None
            or self._torque_sample_time is None
            or self._rpm_sample_time is None
            or now - self._torque_sample_time > 10.0
            or now - self._rpm_sample_time > 10.0
        ):
            return None
        return self._actual_torque_pct / 100.0

    def _create_scheduler(self) -> Obd2PollScheduler:
        """Create the OBD scheduler using the currently requested profile."""
        return Obd2PollScheduler(
            rpm=self._rpm_pid,
            vehicle_speed=self._vehicle_speed_pid,
            manifold_pressure=self._map_pid,
            standard=(
                self._throttle_pid,
                self._engine_load_pid,
                self._equivalence_ratio_pid,
                self._fuel_rate_pid,
                self._maf_pid,
            ),
            performance=(
                self._throttle_pid,
                self._engine_load_pid,
                self._ignition_timing_pid,
            ),
            engine=(
                self._engine_load_pid,
                self._absolute_engine_load_pid,
                self._coolant_pid,
                self._intake_temp_pid,
                self._ignition_timing_pid,
                self._voltage_pid,
            ),
            ecu=(
                self._actual_torque_pid,
                self._reference_torque_pid,
                self._fuel_system_status_pid,
                self._short_term_fuel_trim_pid,
                self._long_term_fuel_trim_pid,
                self._ignition_timing_pid,
                self._equivalence_ratio_pid,
                self._measured_equivalence_ratio_pid,
                self._absolute_engine_load_pid,
                self._commanded_throttle_pid,
                self._fuel_rail_pressure_pid,
            ),
            trip=(
                self._fuel_rate_pid,
                self._equivalence_ratio_pid,
                self._engine_load_pid,
                self._fuel_level_pid,
            ),
            slow=(
                self._accelerator_pedal_pid,
                self._baro_pid,
                self._coolant_pid,
                self._intake_temp_pid,
                self._fuel_level_pid,
                self._voltage_pid,
            ),
            supported_pids=self._supported_pids,
            profile=self._polling_profile,
        )

    def _update_cached_value(self, decoder: TelemetryDecoder) -> None:
        value = self._read(decoder)
        if decoder.pid == self._fuel_system_status_pid.pid:
            if isinstance(value, tuple):
                self._fuel_system_status_1, self._fuel_system_status_2 = value
            return
        if isinstance(value, tuple):
            raise TypeError("Expected a numeric OBD-II response")
        if decoder.pid == self._actual_torque_pid.pid:
            self._actual_torque_pct = value
            self._torque_sample_time = time.monotonic() if value is not None else None
            return
        if decoder.pid == self._reference_torque_pid.pid:
            self._reference_torque_nm = value
            return
        if value is None:
            return
        pid = decoder.pid
        if pid == self._rpm_pid.pid:
            self._rpm = value
            self._rpm_sample_time = time.monotonic()
        elif pid == self._vehicle_speed_pid.pid:
            self._vehicle_speed_kph = value
        elif pid == self._map_pid.pid:
            self._map_kpa = value
        elif pid == self._throttle_pid.pid:
            self._throttle_pct = value
        elif pid == self._commanded_throttle_pid.pid:
            self._commanded_throttle_pct = value
        elif pid == self._accelerator_pedal_pid.pid:
            self._accelerator_pedal_pct = value
        elif pid == self._engine_load_pid.pid:
            self._engine_load_pct = value
        elif pid == self._absolute_engine_load_pid.pid:
            self._absolute_engine_load_pct = value
        elif pid == self._short_term_fuel_trim_pid.pid:
            self._short_term_fuel_trim_pct = value
        elif pid == self._long_term_fuel_trim_pid.pid:
            self._long_term_fuel_trim_pct = value
        elif pid == self._ignition_timing_pid.pid:
            self._ignition_timing_advance_deg = value
        elif pid == self._equivalence_ratio_pid.pid:
            self._commanded_equivalence_ratio = value
        elif pid == self._measured_equivalence_ratio_pid.pid:
            self._measured_equivalence_ratio = value
        elif pid == self._fuel_rail_pressure_pid.pid:
            self._fuel_rail_pressure_kpa = value
        elif pid == self._fuel_rate_pid.pid:
            self._fuel_rate_lph = value
        elif pid == self._maf_pid.pid:
            self._maf_gps = value
        elif pid == self._baro_pid.pid:
            self._baro_kpa = value
        elif pid == self._coolant_pid.pid:
            self._coolant_temp_c = value
        elif pid == self._intake_temp_pid.pid:
            self._intake_temp_c = value
        elif pid == self._fuel_level_pid.pid:
            self._fuel_level_pct = value
        elif pid == self._voltage_pid.pid:
            self._control_voltage = value

    def _read(self, pid_decoder: ObdPidDecoder[T]) -> T | None:
        if self._supported_pids is not None and pid_decoder.pid not in self._supported_pids:
            return None
        responses = self._adapter.request(Obd2Request(mode=0x01, pid=pid_decoder.pid))
        if not responses:
            event(
                LOGGER,
                logging.DEBUG,
                "pid.no_response",
                "OBD PID returned no data",
                obd_pid=pid_decoder.pid,
            )
            return None
        return pid_decoder.decode(responses[0].data)

    def _discover_supported_pids(self) -> set[int] | None:
        supported: set[int] = set()
        found_response = False
        range_start = 0x00
        try:
            while range_start <= 0xE0:
                responses = self._adapter.request(Obd2Request(mode=0x01, pid=range_start))
                if not responses:
                    break
                range_pids: set[int] = set()
                for response in responses:
                    if len(response.data) < 4:
                        continue
                    found_response = True
                    range_pids.update(
                        self._decode_supported_pid_bitmap(range_start, response.data[:4])
                    )
                supported.update(range_pids)
                next_range = range_start + 0x20
                if next_range not in range_pids:
                    break
                range_start = next_range
        except Obd2Error as exc:
            event(
                LOGGER,
                logging.WARNING,
                "pids.discovery_failed",
                "OBD capability discovery unavailable; using fallback polling",
                exception_type=type(exc).__name__,
            )
            return None
        return supported if found_response else None

    @staticmethod
    def _decode_supported_pid_bitmap(range_start: int, bitmap: bytes) -> set[int]:
        supported: set[int] = set()
        for byte_index, value in enumerate(bitmap):
            for bit_index in range(8):
                if value & (0x80 >> bit_index):
                    supported.add(range_start + byte_index * 8 + bit_index + 1)
        return supported

    @staticmethod
    def _rpm_to_rad_s(value: float | None) -> float | None:
        return None if value is None else value * 2.0 * math.pi / 60.0

    @staticmethod
    def _kph_to_mps(value: float | None) -> float | None:
        return None if value is None else value / 3.6

    @staticmethod
    def _percent_to_fraction(value: float | None) -> float | None:
        return None if value is None else value / 100.0

    @staticmethod
    def _kpa_to_pa(value: float | None) -> float | None:
        return None if value is None else value * 1000.0

    @staticmethod
    def _gps_to_kg_s(value: float | None) -> float | None:
        return None if value is None else value / 1000.0

    @staticmethod
    def _lph_to_m3_s(value: float | None) -> float | None:
        return None if value is None else value / 1000.0 / 3600.0

    @staticmethod
    def _celsius_to_kelvin(value: float | None) -> float | None:
        return None if value is None else value + 273.15

    @staticmethod
    def _calculate_boost_pa(map_kpa: float | None, baro_kpa: float | None) -> float | None:
        if map_kpa is None or baro_kpa is None:
            return None
        return (map_kpa - baro_kpa) * 1000.0
