# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Concrete no-op lighting request handler."""

from ui.lighting.lighting_request_handler_if import LightingRequestHandlerIf
from ui.lighting.lighting_values import CustomPatternMode, LightingColor


class LightingRequestHandlerStub(LightingRequestHandlerIf):
    """Ignore semantic lighting requests."""

    def request_power(self, enabled: bool) -> None:
        pass

    def request_color(self, color: LightingColor) -> None:
        pass

    def request_brightness(self, percent: int) -> None:
        pass

    def request_pattern(self, pattern_index: int) -> None:
        pass

    def request_music_mode(self, mode_index: int) -> None:
        pass

    def request_connect(self) -> None:
        pass

    def request_disconnect(self) -> None:
        pass

    def request_reconnect(self) -> None:
        pass

    def request_color_temperature(self, percent: int) -> None:
        pass

    def request_custom_pattern(self, mode: CustomPatternMode) -> None:
        pass

    def request_pattern_direction(self, forward: bool) -> None:
        pass

    def request_refresh(self) -> None:
        pass
