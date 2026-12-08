# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Requests emitted by a lighting control UI."""

from abc import ABC, abstractmethod

from ui.lighting.lighting_values import CustomPatternMode, LightingColor


class LightingRequestHandlerIf(ABC):
    """Handle semantic lighting changes requested by a UI."""

    @abstractmethod
    def request_power(self, enabled: bool) -> None:
        """Request that lighting power be enabled or disabled.

        @param enabled True to enable lighting power.
        """
        ...

    @abstractmethod
    def request_color(self, color: LightingColor) -> None:
        """Request a normalized RGB lighting color.

        @param color Requested RGB color.
        """
        ...

    @abstractmethod
    def request_brightness(self, percent: int) -> None:
        """Request brightness from zero through 100 percent.

        @param percent Requested brightness percentage in the range 0..100.
        """
        ...

    @abstractmethod
    def request_pattern(self, pattern_index: int) -> None:
        """Request a controller lighting pattern.

        @param pattern_index Controller-defined pattern index.
        """
        ...

    @abstractmethod
    def request_music_mode(self, mode_index: int) -> None:
        """Request a music-reactive mode.

        @param mode_index Controller-defined music mode index.
        """
        ...

    @abstractmethod
    def request_connect(self) -> None:
        """Connect to the configured device."""
        ...

    @abstractmethod
    def request_disconnect(self) -> None:
        """Disconnect from the configured device."""
        ...

    @abstractmethod
    def request_reconnect(self) -> None:
        """Reconnect to the configured device."""
        ...

    @abstractmethod
    def request_color_temperature(self, percent: int) -> None:
        """Select the white color temperature.

        @param percent White balance in the inclusive range 0 through 100.
        """
        ...

    @abstractmethod
    def request_custom_pattern(self, mode: CustomPatternMode) -> None:
        """Select a custom animation mode.

        @param mode Supported custom animation mode.
        """
        ...

    @abstractmethod
    def request_pattern_direction(self, forward: bool) -> None:
        """Set the custom animation direction.

        @param forward True for forward movement.
        """
        ...

    @abstractmethod
    def request_refresh(self) -> None:
        """Refresh from the current controller snapshot."""
        ...
