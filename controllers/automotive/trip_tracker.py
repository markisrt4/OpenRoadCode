# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Derived automotive trip tracker."""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime
from uuid import uuid4

from common.logging.structured import event
from controllers.automotive.fuel_model import FuelModel
from controllers.automotive.trip_if import TripIf
from controllers.automotive.trip_state import TripState, TripStatus
from controllers.automotive.vehicle_state import VehicleState
from controllers.navigation.navigation_state import GroundMotionState, PositionState

LOGGER = logging.getLogger("automotive.trip")


class TripTracker(TripIf):
    """Accumulate normalized observations into an immutable trip snapshot."""

    def __init__(
        self,
        *,
        moving_threshold_m_s: float = 0.5,
        pause_after_s: float = 3.0,
        fuel_model: FuelModel | None = None,
        boost_threshold_pa: float = 5000.0,
        high_load_threshold: float = 0.75,
    ) -> None:
        if moving_threshold_m_s < 0.0:
            raise ValueError("moving_threshold_m_s must not be negative")
        if pause_after_s < 0.0:
            raise ValueError("pause_after_s must not be negative")
        if boost_threshold_pa < 0.0:
            raise ValueError("boost_threshold_pa must not be negative")
        if not 0.0 <= high_load_threshold <= 1.0:
            raise ValueError("high_load_threshold must be between 0 and 1")
        self._moving_threshold_m_s = moving_threshold_m_s
        self._pause_after_s = pause_after_s
        self._fuel_model = fuel_model or FuelModel()
        self._boost_threshold_pa = boost_threshold_pa
        self._high_load_threshold = high_load_threshold
        self._state: TripState
        self._pending_position: tuple[float, float] | None
        self.reset()

    def observe_vehicle_state(self, state: VehicleState) -> None:
        """Consume vehicle speed and fuel-flow telemetry when available."""
        if state.vehicle_speed_m_s is not None:
            self._observe_speed(state.timestamp, state.vehicle_speed_m_s)
        self._observe_boost(
            state.timestamp,
            state.boost_pressure_pa,
            state.vehicle_speed_m_s,
        )
        self._observe_fuel(
            state.timestamp,
            self._fuel_model.fuel_flow_m3_s(state),
            state.vehicle_speed_m_s,
            self._is_high_load(state),
        )

    def observe_position_state(self, state: PositionState) -> None:
        """Capture usable geographic position independently of motion."""
        if not state.has_fix or state.latitude_deg is None or state.longitude_deg is None:
            return

        if self._state.started_at is None:
            self._pending_position = (state.latitude_deg, state.longitude_deg)
            return

        start_lat = self._state.start_latitude_deg
        start_lon = self._state.start_longitude_deg
        if start_lat is None or start_lon is None:
            start_lat, start_lon = state.latitude_deg, state.longitude_deg

        self._state = replace(
            self._state,
            start_latitude_deg=start_lat,
            start_longitude_deg=start_lon,
            current_latitude_deg=state.latitude_deg,
            current_longitude_deg=state.longitude_deg,
        )

    def observe_ground_motion_state(self, state: GroundMotionState) -> None:
        """Consume provider-neutral ground speed when available."""
        if state.speed_mps is not None:
            self._observe_speed(state.received_at, state.speed_mps)

    def snapshot(self) -> TripState:
        """Return the current immutable trip snapshot."""
        return self._state

    def finish(self, ended_at: datetime | None = None) -> TripState:
        """Finish the current trip and retain its final snapshot."""
        if self._state.status is TripStatus.IDLE:
            return self._state
        if self._state.status is TripStatus.COMPLETE:
            return self._state

        final_time = ended_at or self._last_sample_at or self._state.started_at
        self._state = replace(
            self._state,
            status=TripStatus.COMPLETE,
            ended_at=final_time,
            end_latitude_deg=self._state.current_latitude_deg,
            end_longitude_deg=self._state.current_longitude_deg,
        )
        event(
            LOGGER,
            logging.INFO,
            "trip.completed",
            "Trip completed",
            operation_id=self._trip_operation_id,
        )
        return self._state

    def reset(self) -> None:
        """Discard current trip state and return to idle."""
        if getattr(self, "_trip_operation_id", None) is not None:
            event(
                LOGGER,
                logging.INFO,
                "trip.reset",
                "Trip reset",
                operation_id=self._trip_operation_id,
            )
        self._trip_operation_id: str | None = None
        self._state = TripState()
        self._last_sample_at: datetime | None = None
        self._last_speed_m_s: float | None = None
        self._pending_position = None
        self._stationary_since: datetime | None = None
        self._last_fuel_sample_at: datetime | None = None
        self._last_fuel_flow_m3_s: float | None = None
        self._last_fuel_boost_active: bool | None = None
        self._last_fuel_high_load_active: bool | None = None
        self._last_boost_sample_at: datetime | None = None
        self._last_boost_speed_m_s: float | None = None
        self._last_boost_active: bool | None = None

    def _observe_speed(self, timestamp: datetime, speed_m_s: float) -> None:
        speed = max(0.0, speed_m_s)
        moving = speed >= self._moving_threshold_m_s

        if self._state.status is TripStatus.IDLE:
            if not moving:
                self._last_sample_at = timestamp
                self._last_speed_m_s = speed
                return
            self._start(timestamp)

        if self._state.status is TripStatus.COMPLETE:
            return

        if self._last_sample_at is not None:
            dt_s = (timestamp - self._last_sample_at).total_seconds()
            if dt_s > 0.0:
                previous_speed = self._last_speed_m_s if self._last_speed_m_s is not None else speed
                interval_distance_m = 0.5 * (previous_speed + speed) * dt_s
                interval_moving = previous_speed >= self._moving_threshold_m_s or moving

                moving_s = self._state.moving_s + (dt_s if interval_moving else 0.0)
                stopped_s = self._state.stopped_s + (0.0 if interval_moving else dt_s)
                distance_m = self._state.distance_m + interval_distance_m

                self._state = replace(
                    self._state,
                    elapsed_s=self._state.elapsed_s + dt_s,
                    moving_s=moving_s,
                    stopped_s=stopped_s,
                    distance_m=distance_m,
                    average_speed_m_s=(distance_m / moving_s if moving_s > 0.0 else None),
                )

        maximum = self._state.maximum_speed_m_s
        if maximum is None or speed > maximum:
            maximum = speed

        if moving:
            self._stationary_since = None
            status = TripStatus.ACTIVE
        else:
            if self._stationary_since is None:
                self._stationary_since = timestamp
            stationary_s = (timestamp - self._stationary_since).total_seconds()
            status = TripStatus.PAUSED if stationary_s >= self._pause_after_s else TripStatus.ACTIVE

        previous_status = self._state.status
        self._state = replace(
            self._state,
            status=status,
            maximum_speed_m_s=maximum,
        )
        if previous_status != status:
            event(
                LOGGER,
                logging.INFO,
                "trip.status_changed",
                "Trip motion status changed",
                status=status.value,
                operation_id=self._trip_operation_id,
            )
        self._last_sample_at = timestamp
        self._last_speed_m_s = speed

    def _observe_boost(
        self,
        timestamp: datetime,
        boost_pressure_pa: float | None,
        speed_m_s: float | None,
    ) -> None:
        if boost_pressure_pa is None or self._state.status is TripStatus.IDLE:
            return

        boost_pa = max(0.0, boost_pressure_pa)
        active = boost_pa > self._boost_threshold_pa
        peak = self._state.peak_boost_pa
        if peak is None or boost_pa > peak:
            peak = boost_pa

        boost_time_s = self._state.boost_time_s
        boost_distance_m = self._state.boost_distance_m

        if self._last_boost_sample_at is not None:
            dt_s = (timestamp - self._last_boost_sample_at).total_seconds()
            if dt_s > 0.0 and (self._last_boost_active or active):
                boost_time_s += dt_s
                current_speed = max(0.0, speed_m_s or 0.0)
                previous_speed = (
                    current_speed
                    if self._last_boost_speed_m_s is None
                    else self._last_boost_speed_m_s
                )
                boost_distance_m += 0.5 * (previous_speed + current_speed) * dt_s

        self._state = replace(
            self._state,
            boost_time_s=boost_time_s,
            boost_distance_m=boost_distance_m,
            peak_boost_pa=peak,
        )
        self._last_boost_sample_at = timestamp
        self._last_boost_speed_m_s = max(0.0, speed_m_s or 0.0)
        self._last_boost_active = active

    def _observe_fuel(
        self,
        timestamp: datetime,
        fuel_flow_m3_s: float | None,
        speed_m_s: float | None,
        high_load_active: bool,
    ) -> None:
        if fuel_flow_m3_s is None or self._state.status is TripStatus.IDLE:
            return
        flow = max(0.0, fuel_flow_m3_s)
        fuel_used = self._state.fuel_used_m3 or 0.0
        boost_fuel_used = self._state.boost_fuel_used_m3
        high_load_fuel_used = self._state.high_load_fuel_used_m3
        boost_active = bool(self._last_boost_active)

        if self._last_fuel_sample_at is not None and self._last_fuel_flow_m3_s is not None:
            dt_s = (timestamp - self._last_fuel_sample_at).total_seconds()
            if dt_s > 0.0:
                interval_fuel = 0.5 * (self._last_fuel_flow_m3_s + flow) * dt_s
                fuel_used += interval_fuel
                if self._last_fuel_boost_active or boost_active:
                    boost_fuel_used += interval_fuel
                if self._last_fuel_high_load_active or high_load_active:
                    high_load_fuel_used += interval_fuel

        instantaneous = None
        if speed_m_s is not None and speed_m_s > self._moving_threshold_m_s and flow > 0.0:
            instantaneous = flow / speed_m_s

        average = None
        if self._state.distance_m > 0.0 and fuel_used > 0.0:
            average = fuel_used / self._state.distance_m

        self._state = replace(
            self._state,
            fuel_used_m3=fuel_used,
            instantaneous_fuel_consumption_m3_per_m=instantaneous,
            average_fuel_consumption_m3_per_m=average,
            boost_fuel_used_m3=boost_fuel_used,
            high_load_fuel_used_m3=high_load_fuel_used,
        )
        self._last_fuel_sample_at = timestamp
        self._last_fuel_flow_m3_s = flow
        self._last_fuel_boost_active = boost_active
        self._last_fuel_high_load_active = high_load_active

    def _is_high_load(self, state: VehicleState) -> bool:
        load = (
            state.absolute_engine_load
            if state.absolute_engine_load is not None
            else state.engine_load
        )
        return load is not None and load >= self._high_load_threshold

    def _start(self, timestamp: datetime) -> None:
        self._trip_operation_id = uuid4().hex
        event(
            LOGGER,
            logging.INFO,
            "trip.started",
            "Trip started",
            operation_id=self._trip_operation_id,
        )
        latitude = longitude = None
        if self._pending_position is not None:
            latitude, longitude = self._pending_position

        self._state = TripState(
            status=TripStatus.ACTIVE,
            started_at=timestamp,
            start_latitude_deg=latitude,
            start_longitude_deg=longitude,
            current_latitude_deg=latitude,
            current_longitude_deg=longitude,
        )
        self._last_sample_at = timestamp
        self._last_speed_m_s = 0.0
