# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""UI contract and values for lighting state."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ui.lighting.lighting_values import (
    CustomPatternMode,
    LightingCapabilities,
    LightingConnection,
    LightingMode,
    LightingOperation,
    LightingValidity,
    validate_settings,
)
from ui.lighting.lighting_values import (
    LightingColor as LightingColor,
)

if TYPE_CHECKING:
    from ui.lighting.lighting_request_handler_if import LightingRequestHandlerIf


@dataclass(frozen=True, slots=True)
class LightingState:
    """Contain one complete snapshot of lighting settings and request status.

    Missing settings have no known value. Pending operations may repeat when
    multiple requests of the same kind are outstanding.
    """

    connection: LightingConnection = LightingConnection.UNAVAILABLE
    device_address: str | None = None
    device_name: str | None = None
    power_enabled: bool | None = None
    color: LightingColor | None = None
    brightness_percent: int | None = None
    color_temperature_percent: int | None = None
    pattern_index: int | None = None
    music_mode: int | None = None
    custom_pattern_mode: CustomPatternMode | None = None
    custom_pattern_forward: bool | None = None
    active_mode: LightingMode = LightingMode.UNKNOWN
    validity: LightingValidity = LightingValidity.UNAVAILABLE
    capabilities: LightingCapabilities = LightingCapabilities()
    pending_operations: tuple[LightingOperation, ...] = ()
    status_message: str | None = None
    error_message: str | None = None
    connection_error: str | None = None

    @property
    def connected(self) -> bool:
        """Report whether the controller is connected.

        @return True when connected.
        """
        return self.connection is LightingConnection.CONNECTED

    def __post_init__(self) -> None:
        if not isinstance(self.connection, LightingConnection):
            raise TypeError("invalid lighting connection")
        if not isinstance(self.validity, LightingValidity):
            raise TypeError("invalid lighting validity")
        if not isinstance(self.capabilities, LightingCapabilities):
            raise TypeError("invalid lighting capabilities")
        if not isinstance(self.pending_operations, tuple) or not all(
            isinstance(item, LightingOperation) for item in self.pending_operations
        ):
            raise TypeError("pending operations must be a tuple of operations")
        if self.validity is LightingValidity.CONFIRMED and (
            not self.connected or not self.capabilities.device_reported_state
        ):
            raise ValueError("confirmed settings require connected readback support")
        if self.validity is LightingValidity.UNAVAILABLE:
            if self.connection is not LightingConnection.UNAVAILABLE:
                raise ValueError("unavailable settings require an unavailable controller")
        elif self.connection is LightingConnection.UNAVAILABLE:
            raise ValueError("unavailable controller requires unavailable settings")
        if self.validity is LightingValidity.COMMANDED and not self.connected:
            raise ValueError("disconnected commanded settings are last known")
        for value in (
            self.device_address,
            self.device_name,
            self.status_message,
            self.error_message,
            self.connection_error,
        ):
            if value is not None and not isinstance(value, str):
                raise TypeError("lighting identity and messages must be strings")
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


class LightingUiIf(ABC):
    """Display complete lighting state and emit semantic lighting requests."""

    @abstractmethod
    def set_lighting_state(self, state: LightingState | None) -> None:
        """Set the displayed lighting snapshot, or clear unavailable state.

        @param state Complete state snapshot, or None when unavailable.
        """
        ...

    @abstractmethod
    def set_lighting_request_handler(
        self,
        handler: "LightingRequestHandlerIf | None",
    ) -> None:
        """Connect or clear the handler for user lighting requests.

        @param handler Request consumer, or None to disconnect it.
        """
        ...
