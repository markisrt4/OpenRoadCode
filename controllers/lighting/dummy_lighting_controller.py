# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from __future__ import annotations

from concurrent.futures import Future
from dataclasses import replace
from threading import Lock
from typing import Unpack

from controllers.lighting.lighting_capabilities import LEDDMX_CAPABILITIES
from controllers.lighting.lighting_controller_if import LightingControllerIf
from controllers.lighting.lighting_types import (
    CustomPatternMode,
    LightingState,
    LightingStateChanges,
    RgbColor,
)
from ui.lighting.lighting_values import LightingMode, validate_integer


class DummyLightingController(LightingControllerIf):
    """Stateful no-hardware lighting controller for development and tests."""

    def __init__(
        self,
        initial_state: LightingState | None = None,
    ) -> None:
        self._state = initial_state or LightingState(
            capabilities=replace(LEDDMX_CAPABILITIES, host_music=True)
        )
        self._closed = False
        self._host_music_enabled = False
        self._lock = Lock()

    @property
    def is_connected(self) -> bool:
        return self.current_state().connected

    def current_state(self) -> LightingState:
        with self._lock:
            return self._state

    def connect(self) -> Future[None]:
        return self._update(connected=True)

    def reconnect(self) -> Future[None]:
        return self.connect()

    def disconnect(self) -> Future[None]:
        return self._update(connected=False)

    def close(self) -> None:
        with self._lock:
            self._state = self._state.updated(connected=False)
            self._host_music_enabled = False
            self._closed = True

    def set_power(self, enabled: bool) -> Future[None]:
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a boolean")
        return self._update(power_enabled=enabled)

    def set_color(self, color: RgbColor) -> Future[None]:
        return self._update(color=color, active_mode=LightingMode.STATIC_RGB)

    def set_brightness(self, percent: int) -> Future[None]:
        validate_integer("percent", percent, 100)
        return self._update(brightness_percent=percent)

    def set_color_temperature(self, percent: int) -> Future[None]:
        validate_integer("percent", percent, 100)
        return self._update(
            color_temperature_percent=percent, active_mode=LightingMode.COLOR_TEMPERATURE
        )

    def set_pattern(self, pattern_index: int) -> Future[None]:
        validate_integer("pattern_index", pattern_index, 210)
        return self._update(
            pattern_index=pattern_index,
            active_mode=LightingMode.BUILTIN_PATTERN if pattern_index else LightingMode.EFFECT_OFF,
        )

    def set_music_mode(self, eq_mode: int) -> Future[None]:
        validate_integer("eq_mode", eq_mode, 255)
        return self._update(
            music_mode=eq_mode,
            active_mode=LightingMode.DEVICE_MUSIC if eq_mode else LightingMode.EFFECT_OFF,
        )

    def set_custom_pattern_mode(
        self,
        mode: CustomPatternMode,
    ) -> Future[None]:
        if not isinstance(mode, CustomPatternMode):
            raise TypeError("invalid custom pattern mode")
        return self._update(
            custom_pattern_mode=mode,
            active_mode=(
                LightingMode.EFFECT_OFF
                if mode is CustomPatternMode.OFF
                else LightingMode.CUSTOM_PATTERN
            ),
        )

    def set_custom_pattern_direction(
        self,
        is_forward: bool,
    ) -> Future[None]:
        if not isinstance(is_forward, bool):
            raise TypeError("is_forward must be a boolean")
        return self._update(custom_pattern_forward=is_forward)

    @property
    def host_music_enabled(self) -> bool:
        """Return whether the attached analyzer owns the simulated output."""
        with self._lock:
            return self._host_music_enabled

    def set_host_music_enabled(self, enabled: bool) -> None:
        """Grant or release host music control on the simulated controller."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a boolean")
        with self._lock:
            if self._closed:
                raise RuntimeError("lighting controller is closed")
            self._host_music_enabled = enabled
            if not enabled and self._state.active_mode is LightingMode.HOST_MUSIC:
                self._state = self._state.updated(active_mode=LightingMode.STATIC_RGB)

    def apply_host_music(self, color: RgbColor, brightness: int) -> Future[None] | None:
        """Apply an analyzer frame only while the analyzer owns active output."""
        with self._lock:
            if (
                not self._host_music_enabled
                or not self._state.connected
                or self._state.power_enabled is False
            ):
                return None
            self._state = self._state.updated(
                color=color, brightness_percent=brightness, active_mode=LightingMode.HOST_MUSIC
            )
        return self._done()

    def _update(self, **changes: Unpack[LightingStateChanges]) -> Future[None]:
        with self._lock:
            if self._closed:
                return self._failed(RuntimeError("lighting controller is closed"))
            updated = self._state.updated(**changes)
            disconnected = changes.get("connected") is False
            if "active_mode" in changes or disconnected:
                self._host_music_enabled = False
            if disconnected and updated.active_mode is LightingMode.HOST_MUSIC:
                updated = updated.updated(active_mode=LightingMode.STATIC_RGB)
            self._state = updated
        return self._done()

    @staticmethod
    def _done() -> Future[None]:
        future: Future[None] = Future()
        future.set_result(None)
        return future

    @staticmethod
    def _failed(exc: Exception) -> Future[None]:
        future: Future[None] = Future()
        future.set_exception(exc)
        return future
