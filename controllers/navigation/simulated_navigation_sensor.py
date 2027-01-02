# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Deterministic simulated motion input for the navigation solution."""

from __future__ import annotations

from navigationforge.simulated_navigation import simulated_imu

from controllers.navigation.navigation_sensor_if import MotionSample, NavigationSensorIf


class SimulatedNavigationSensor(NavigationSensorIf):
    """Provide repeatable IMU-like motion without physical sensor hardware."""

    def __init__(self, profile: str = "driving", step_radians: float = 0.08) -> None:
        self._profile = profile.strip().lower()
        self._step_rad = step_radians
        self._phase_rad = 0.0
        self._connected = False

    @property
    def is_connected(self) -> bool:
        return self._connected

    def connect(self) -> None:
        self._connected = True

    def disconnect(self) -> None:
        self._connected = False

    def read_motion(self) -> MotionSample:
        if not self._connected:
            raise RuntimeError("simulated navigation sensor is not connected")

        self._phase_rad += self._step_rad
        acceleration_mps2, angular_velocity_rad_s = simulated_imu(self._profile, self._phase_rad)
        return MotionSample(acceleration_mps2, angular_velocity_rad_s)
