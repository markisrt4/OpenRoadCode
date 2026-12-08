# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TypedDict, Unpack

from ui.lighting.lighting_values import (
    CustomPatternMode as CustomPatternMode,
)
from ui.lighting.lighting_values import (
    LightingCapabilities,
    LightingColor,
    LightingConnection,
    LightingMode,
    validate_settings,
)

RgbColor = LightingColor


class LightingStateChanges(TypedDict, total=False):
    connected: bool
    connection: LightingConnection
    device_address: str | None
    device_name: str | None
    connection_error: str | None
    current_settings: bool
    power_enabled: bool | None
    color: RgbColor | None
    brightness_percent: int | None
    color_temperature_percent: int | None
    pattern_index: int | None
    music_mode: int | None
    custom_pattern_mode: CustomPatternMode | None
    custom_pattern_forward: bool | None
    active_mode: LightingMode


@dataclass(frozen=True, slots=True)
class LightingState:
    """Immutable controller snapshot of successfully commanded settings."""

    connected: bool = False
    connection: LightingConnection = LightingConnection.DISCONNECTED
    capabilities: LightingCapabilities = LightingCapabilities()
    device_address: str | None = None
    device_name: str | None = None
    connection_error: str | None = None
    current_settings: bool = True
    power_enabled: bool | None = None
    color: RgbColor | None = None
    brightness_percent: int | None = None
    color_temperature_percent: int | None = None
    pattern_index: int | None = None
    music_mode: int | None = None
    custom_pattern_mode: CustomPatternMode | None = None
    custom_pattern_forward: bool | None = None
    active_mode: LightingMode = LightingMode.UNKNOWN

    def __post_init__(self) -> None:
        if self.connected and self.connection is LightingConnection.DISCONNECTED:
            object.__setattr__(self, "connection", LightingConnection.CONNECTED)
        validate_settings(
            power_enabled=self.power_enabled,
            color=self.color,
            brightness_percent=self.brightness_percent,
            color_temperature_percent=self.color_temperature_percent,
            pattern_index=self.pattern_index,
            music_mode=self.music_mode,
            custom_pattern_mode=self.custom_pattern_mode,
            custom_pattern_forward=self.custom_pattern_forward,
            active_mode=self.active_mode,
        )

    @property
    def has_settings(self) -> bool:
        """Return whether at least one commanded value is known."""
        return any(
            value is not None
            for value in (
                self.power_enabled,
                self.color,
                self.brightness_percent,
                self.color_temperature_percent,
                self.pattern_index,
                self.music_mode,
                self.custom_pattern_mode,
                self.custom_pattern_forward,
            )
        )

    def updated(self, **changes: Unpack[LightingStateChanges]) -> LightingState:
        """Return a validated copy with selected fields replaced.

        @param changes Field names and replacement values.
        @return Updated lighting state.
        """
        if "connected" in changes and "connection" not in changes:
            changes["connection"] = (
                LightingConnection.CONNECTED
                if changes["connected"]
                else LightingConnection.DISCONNECTED
            )
        return replace(self, **changes)
