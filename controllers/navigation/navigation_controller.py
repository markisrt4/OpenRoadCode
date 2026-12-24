# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Coordinate vehicle motion, orientation, and optional position state."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from datetime import datetime
from threading import Lock

from navigationforge.complementary_orientation_estimator import ComplementaryOrientationEstimator
from navigationforge.gnss import has_usable_position
from navigationforge.ground_motion_source_if import GroundMotionSourceIf
from navigationforge.inertial import InertialEstimator, InertialSample, calibrate_stationary
from navigationforge.kinematics import Vector3
from navigationforge.motion_calibration import MotionCalibration
from navigationforge.navigation_state import GroundMotionState, NavigationState, PositionState
from navigationforge.orientation_estimator_if import OrientationEstimatorIf

from controllers.navigation.navigation_controller_if import NavigationControllerIf
from controllers.navigation.navigation_gps_source_if import NavigationGpsSourceIf
from controllers.navigation.navigation_sensor_if import MotionSample, NavigationSensorIf


def _inertial_sample(motion: MotionSample) -> InertialSample:
    return InertialSample(motion.acceleration_mps2, motion.angular_velocity_rad_s)


class NavigationController(NavigationControllerIf):
    """Coordinate normalized navigation inputs into current vehicle state."""

    STANDARD_GRAVITY_MPS2 = 9.80665

    def __init__(
        self,
        sensor: NavigationSensorIf,
        filter_time_constant_s: float = 0.5,
        orientation_estimator: OrientationEstimatorIf | None = None,
        gps_source: NavigationGpsSourceIf | None = None,
        ground_motion_source: GroundMotionSourceIf | None = None,
        monotonic_clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], datetime] = datetime.now,
        sleeper: Callable[[float], None] = time.sleep,
        motion_retry_interval_s: float = 3.0,
    ) -> None:
        self._sensor = sensor
        self._gps_source = gps_source
        self._ground_motion_source = ground_motion_source
        estimator = (
            orientation_estimator
            if orientation_estimator is not None
            else ComplementaryOrientationEstimator(filter_time_constant_s=filter_time_constant_s)
        )
        self._inertial_estimator = InertialEstimator(estimator)
        self._monotonic_clock = monotonic_clock
        self._wall_clock = wall_clock
        if motion_retry_interval_s < 0.0:
            raise ValueError("motion_retry_interval_s must not be negative")
        self._sleeper = sleeper
        self._motion_retry_interval_s = motion_retry_interval_s
        self._next_motion_retry_time: float | None = None
        self._started = False
        self._last_sample_time: float | None = None
        self._state_lock = Lock()
        # The command server can calibrate or reset while the runtime samples.
        self._motion_lock = Lock()
        self._position_state: PositionState | None = None
        self._host_position_state: PositionState | None = None
        self._host_position_at = float("-inf")
        self._host_location_suspended = False
        self._ground_motion_state: GroundMotionState | None = None
        self._calibration: MotionCalibration | None = None
        self._motion_available = False
        self._motion_status: str | None = None

    @property
    def is_started(self) -> bool:
        return self._started

    @property
    def is_available(self) -> bool:
        return True

    @property
    def status_message(self) -> str | None:
        return self._motion_status

    @property
    def calibration(self) -> MotionCalibration | None:
        """Return the active stationary calibration, if any."""
        return self._calibration

    def start(self) -> None:
        """Start all configured navigation sources."""
        if self._started:
            return

        gps_started = False
        ground_motion_started = False
        self._motion_available = False
        self._motion_status = None
        try:
            try:
                self._sensor.connect()
                self._start_inertial_estimator(self._sensor.read_motion())
                self._motion_available = True
                self._motion_status = None
                self._next_motion_retry_time = None
            except Exception as error:
                # Inertial sensing improves the navigation solution, but GPS,
                # routing, and command handling remain useful without it.
                self._motion_status = f"IMU unavailable: {error}"
                self._next_motion_retry_time = (
                    self._monotonic_clock() + self._motion_retry_interval_s
                )
                try:
                    self._sensor.disconnect()
                except Exception:
                    pass
            if self._gps_source is not None:
                self._gps_source.start(self.update_position_state)
                gps_started = True
            if self._ground_motion_source is not None:
                self._ground_motion_source.start(self.update_ground_motion_state)
                ground_motion_started = True
            sample_time = self._monotonic_clock()
        except Exception:
            if ground_motion_started and self._ground_motion_source is not None:
                self._ground_motion_source.stop()
            if gps_started and self._gps_source is not None:
                self._gps_source.stop()
            if self._motion_available:
                self._inertial_estimator.stop()
                self._sensor.disconnect()
            raise

        self._last_sample_time = sample_time
        self._started = True

    def stop(self) -> None:
        """Stop all configured navigation sources."""
        try:
            if self._ground_motion_source is not None:
                self._ground_motion_source.stop()
            if self._gps_source is not None:
                self._gps_source.stop()
        finally:
            with self._motion_lock:
                try:
                    if self._motion_available:
                        try:
                            self._inertial_estimator.stop()
                        finally:
                            self._sensor.disconnect()
                finally:
                    self._started = False
                    self._motion_available = False
                    self._last_sample_time = None
                    self._next_motion_retry_time = None

    def reset_heading(self, heading_rad: float = 0.0) -> None:
        with self._motion_lock:
            self._inertial_estimator.reset_heading(heading_rad)

    def calibrate_stationary(
        self,
        sample_count: int = 100,
        sample_interval_s: float = 0.01,
    ) -> MotionCalibration:
        """Measure sensor biases while the vehicle and sensor are stationary."""
        with self._motion_lock:
            if not self._started:
                raise RuntimeError("navigation controller has not been started")
            if sample_count <= 0:
                raise ValueError("sample_count must be greater than zero")
            if sample_interval_s < 0.0:
                raise ValueError("sample_interval_s must not be negative")

            samples = []
            for index in range(sample_count):
                samples.append(_inertial_sample(self._sensor.read_motion()))
                if sample_interval_s > 0.0 and index + 1 < sample_count:
                    self._sleeper(sample_interval_s)

            calibration = calibrate_stationary(samples)
            average_acceleration = Vector3(
                math.fsum(sample.acceleration_mps2.x for sample in samples) / sample_count,
                math.fsum(sample.acceleration_mps2.y for sample in samples) / sample_count,
                math.fsum(sample.acceleration_mps2.z for sample in samples) / sample_count,
            )
            self._inertial_estimator.stop()
            self._inertial_estimator.start(
                InertialSample(average_acceleration, calibration.angular_velocity_bias_rad_s),
                calibration,
            )
            self._calibration = calibration
            self._last_sample_time = self._monotonic_clock()
            return calibration

    def update_position_state(self, position_state: PositionState) -> None:
        """Accept the latest normalized geographic position update."""
        with self._state_lock:
            self._position_state = position_state
            if position_state.speed_mps is not None or position_state.course_rad is not None:
                self._ground_motion_state = GroundMotionState(
                    received_at=position_state.received_at,
                    speed_mps=position_state.speed_mps,
                    course_rad=position_state.course_rad,
                    source=position_state.source,
                )

    def update_gps_state(self, position_state: PositionState) -> None:
        """Compatibility alias for :meth:`update_position_state`."""
        self.update_position_state(position_state)

    def update_ground_motion_state(self, ground_motion_state: GroundMotionState) -> None:
        """Accept the latest normalized ground-motion update."""
        with self._state_lock:
            self._ground_motion_state = ground_motion_state

    def update_host_position_state(self, position: PositionState) -> None:
        if not has_usable_position(position):
            return
        with self._state_lock:
            self._host_position_state = position
            self._host_position_at = self._monotonic_clock()

    def set_host_location_suspended(self, suspended: bool) -> None:
        with self._state_lock:
            self._host_location_suspended = suspended

    def read_state(self) -> NavigationState:
        """Read motion and return the current navigation state."""
        with self._motion_lock:
            if not self._started or self._last_sample_time is None:
                raise RuntimeError("navigation controller has not been started")

            sample_time = self._monotonic_clock()
            if not self._motion_available:
                self._retry_motion_source(sample_time)
            if self._motion_available:
                raw_motion = self._sensor.read_motion()
                timestamp = self._wall_clock()
                estimate = self._inertial_estimator.update(
                    _inertial_sample(raw_motion),
                    max(0.0, sample_time - self._last_sample_time),
                    timestamp,
                )
                heading_rad = estimate.heading_rad
                pitch_rad = estimate.pitch_rad
                roll_rad = estimate.roll_rad
                linear_acceleration = estimate.linear_acceleration_mps2
                angular_velocity = estimate.angular_velocity_rad_s
            else:
                zero = Vector3(0.0, 0.0, 0.0)
                raw_motion = MotionSample(zero, zero)
                # GPS course is the best available heading-like value without an IMU.
                with self._state_lock:
                    fallback_ground_motion = self._ground_motion_state
                heading_rad = (
                    fallback_ground_motion.course_rad
                    if fallback_ground_motion is not None
                    and fallback_ground_motion.course_rad is not None
                    else 0.0
                )
                pitch_rad = 0.0
                roll_rad = 0.0
                linear_acceleration = zero
                angular_velocity = zero
                timestamp = self._wall_clock()
            self._last_sample_time = sample_time

            with self._state_lock:
                position_state = self._position_state
                if (
                    self._host_position_state is not None
                    and not self._host_location_suspended
                    and self._monotonic_clock() - self._host_position_at <= 10.0
                ):
                    position_state = self._host_position_state
                ground_motion_state = self._ground_motion_state

            return NavigationState(
                timestamp=timestamp,
                heading_rad=heading_rad,
                pitch_rad=pitch_rad,
                roll_rad=roll_rad,
                acceleration_mps2=raw_motion.acceleration_mps2,
                linear_acceleration_mps2=linear_acceleration,
                angular_velocity_rad_s=angular_velocity,
                position=position_state,
                ground_motion=ground_motion_state,
            )

    def _retry_motion_source(self, sample_time: float) -> None:
        """Retry an unavailable inertial source without restarting navigation."""
        retry_time = self._next_motion_retry_time
        if retry_time is not None and sample_time < retry_time:
            return
        try:
            self._sensor.connect()
            self._start_inertial_estimator(self._sensor.read_motion())
        except Exception as error:
            self._motion_status = f"IMU unavailable: {error}"
            self._next_motion_retry_time = sample_time + self._motion_retry_interval_s
            try:
                self._sensor.disconnect()
            except Exception:
                pass
            return
        self._motion_available = True
        self._motion_status = None
        self._next_motion_retry_time = None
        self._last_sample_time = sample_time

    def _start_inertial_estimator(self, motion: MotionSample) -> None:
        self._inertial_estimator.start(_inertial_sample(motion), self._calibration)
