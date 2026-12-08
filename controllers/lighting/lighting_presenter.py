# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Adapt lighting controllers to toolkit-independent lighting UI contracts."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import replace

from common.logging.diagnostics import ComponentLog, diagnostic_action
from common.logging.structured import current_operation
from controllers.lighting.lighting_controller_if import LightingControllerIf
from ui.lighting import (
    CustomPatternMode,
    LightingCapabilities,
    LightingColor,
    LightingConnection,
    LightingOperation,
    LightingRequestHandlerIf,
    LightingState,
    LightingUiIf,
    LightingValidity,
)
from ui.lighting.lighting_values import validate_integer


class LightingPresenter(LightingRequestHandlerIf):
    """Coordinate semantic requests on the UI thread and publish snapshots."""

    def __init__(
        self,
        backend: LightingControllerIf,
        lighting_ui: LightingUiIf | None,
        dispatch: Callable[[Callable[[], None]], None],
    ) -> None:
        self._diagnostics = ComponentLog("lighting.ui", "lighting")
        self._backend = backend
        self._dispatch = dispatch
        self._lighting_ui: LightingUiIf | None = None
        self._state = LightingState()
        self._published: LightingState | None = None
        self._pending: dict[int, LightingOperation] = {}
        self._latest = 0
        self._closed = False
        self._status: str | None = None
        self._error: str | None = None
        if lighting_ui is not None:
            self.attach(lighting_ui)

    def attach(self, lighting_ui: LightingUiIf) -> None:
        """Bind a UI and publish the current snapshot on the UI thread."""
        if self._closed or self._lighting_ui is lighting_ui:
            return
        self.detach()
        self._lighting_ui = lighting_ui
        lighting_ui.set_lighting_request_handler(self)
        self.refresh()

    def detach(self) -> None:
        """Unbind the current UI on the UI thread."""
        lighting_ui = self._lighting_ui
        self._lighting_ui = None
        self._published = None
        if lighting_ui is not None:
            lighting_ui.set_lighting_request_handler(None)

    def close(self) -> None:
        """Detach and ignore queued completions. The runtime owns the controller."""
        self.detach()
        self._closed = True
        self._pending.clear()

    def connect(self) -> None:
        """Connect on screen activation when a lighting backend is available."""
        state = self.refresh()
        if state.connection in (LightingConnection.DISCONNECTED, LightingConnection.FAILED):
            self.request_connect()

    def refresh(self, status_message: str | None = None) -> LightingState:
        """Republish authoritative settings and current request metadata."""
        if self._closed:
            return self._state
        if status_message is not None:
            self._status = status_message
        refresh_error: str | None
        try:
            source = self._backend.current_state()
        except Exception as error:
            self._diagnostics.failed("refresh", error)
            state = self._state
            refresh_error = f"Lighting state unavailable: {error}"
        else:
            refresh_error = None
            validity = LightingValidity.UNKNOWN
            if source.connection is LightingConnection.UNAVAILABLE:
                validity = LightingValidity.UNAVAILABLE
            elif source.has_settings:
                validity = (
                    LightingValidity.COMMANDED
                    if source.connected and source.current_settings
                    else LightingValidity.LAST_KNOWN
                )
            state = LightingState(
                connection=source.connection,
                device_address=source.device_address,
                device_name=source.device_name,
                power_enabled=source.power_enabled,
                color=source.color,
                brightness_percent=source.brightness_percent,
                color_temperature_percent=source.color_temperature_percent,
                pattern_index=source.pattern_index,
                music_mode=source.music_mode,
                custom_pattern_mode=source.custom_pattern_mode,
                custom_pattern_forward=source.custom_pattern_forward,
                active_mode=source.active_mode,
                validity=validity,
                capabilities=source.capabilities,
                connection_error=source.connection_error,
            )
        self._state = replace(
            state,
            pending_operations=tuple(self._pending.values()),
            status_message=self._status if state.connected and not self._pending else None,
            error_message=self._error or refresh_error,
        )
        self._diagnostics.changed("connection", self._state.connected)
        if self._lighting_ui is not None and self._state != self._published:
            self._published = self._state
            self._lighting_ui.set_lighting_state(self._state)
        return self._state

    def request_refresh(self) -> None:
        self.refresh()

    @diagnostic_action("connect")
    def request_connect(self) -> None:
        if any(
            kind in (LightingOperation.CONNECT, LightingOperation.RECONNECT)
            for kind in self._pending.values()
        ):
            return
        self._submit(
            LightingOperation.CONNECT,
            "Lighting connected",
            lambda: self._supported(self._backend.connect, self._capabilities.reconnect),
        )

    @diagnostic_action("disconnect")
    def request_disconnect(self) -> None:
        self._submit(
            LightingOperation.DISCONNECT,
            "Lighting disconnected",
            lambda: self._supported(self._backend.disconnect, self._capabilities.reconnect),
        )

    @diagnostic_action("reconnect")
    def request_reconnect(self) -> None:
        self._submit(
            LightingOperation.RECONNECT,
            "Lighting connected",
            lambda: self._supported(self._backend.reconnect, self._capabilities.reconnect),
        )

    @diagnostic_action("request_power")
    def request_power(self, enabled: bool) -> None:
        self._submit(
            LightingOperation.POWER,
            "Lighting on" if enabled else "Lighting off",
            lambda: self._supported(
                lambda: self._backend.set_power(enabled),
                self._capabilities.power,
                isinstance(enabled, bool),
            ),
        )

    @diagnostic_action("request_color")
    def request_color(self, color: LightingColor) -> None:
        self._submit(
            LightingOperation.COLOR,
            "Lighting color changed",
            lambda: self._supported(
                lambda: self._backend.set_color(color),
                self._capabilities.rgb,
                isinstance(color, LightingColor),
            ),
        )

    @diagnostic_action("request_brightness")
    def request_brightness(self, percent: int) -> None:
        self._request_percent(
            LightingOperation.BRIGHTNESS,
            percent,
            self._backend.set_brightness,
            self._capabilities.brightness,
            f"Brightness: {percent}%",
        )

    @diagnostic_action("request_color_temperature")
    def request_color_temperature(self, percent: int) -> None:
        self._request_percent(
            LightingOperation.TEMPERATURE,
            percent,
            self._backend.set_color_temperature,
            self._capabilities.color_temperature,
            "Lighting temperature changed",
        )

    def _request_percent(
        self,
        kind: LightingOperation,
        percent: int,
        command: Callable[[int], Future[None]],
        supported: bool,
        message: str,
    ) -> None:
        def run() -> Future[None]:
            validate_integer("percent", percent, 100)
            return self._supported(lambda: command(percent), supported)

        self._submit(kind, message, run)

    @diagnostic_action("request_pattern")
    def request_pattern(self, pattern_index: int) -> None:
        self._submit(
            LightingOperation.PATTERN,
            "Lighting effect changed",
            lambda: self._supported(
                lambda: self._backend.set_pattern(pattern_index),
                any(option.identifier == pattern_index for option in self._capabilities.patterns),
                type(pattern_index) is int,
            ),
        )

    @diagnostic_action("request_music_mode")
    def request_music_mode(self, mode_index: int) -> None:
        self._submit(
            LightingOperation.MUSIC,
            "Lighting music mode changed",
            lambda: self._supported(
                lambda: self._backend.set_music_mode(mode_index),
                any(option.identifier == mode_index for option in self._capabilities.music_modes),
                type(mode_index) is int,
            ),
        )

    @diagnostic_action("request_custom_pattern")
    def request_custom_pattern(self, mode: CustomPatternMode) -> None:
        self._submit(
            LightingOperation.CUSTOM_PATTERN,
            "Custom lighting animation changed",
            lambda: self._supported(
                lambda: self._backend.set_custom_pattern_mode(mode),
                mode in self._capabilities.custom_pattern_modes,
                isinstance(mode, CustomPatternMode),
            ),
        )

    @diagnostic_action("request_pattern_direction")
    def request_pattern_direction(self, forward: bool) -> None:
        self._submit(
            LightingOperation.DIRECTION,
            "Lighting animation direction changed",
            lambda: self._supported(
                lambda: self._backend.set_custom_pattern_direction(forward),
                self._capabilities.pattern_direction,
                isinstance(forward, bool),
            ),
        )

    @property
    def _capabilities(self) -> LightingCapabilities:
        return self._state.capabilities

    @staticmethod
    def _supported(
        command: Callable[[], Future[None]], supported: bool, valid: bool = True
    ) -> Future[None]:
        if not valid:
            raise ValueError("Invalid lighting request")
        if not supported:
            raise ValueError("Lighting operation is unavailable for this controller")
        return command()

    def _submit(
        self, kind: LightingOperation, success: str, command: Callable[[], Future[None]]
    ) -> None:
        if self._closed or self._lighting_ui is None:
            return
        self._latest += 1
        sequence = self._latest
        operation_id = current_operation()
        self._pending[sequence] = kind
        self._status = None
        self.refresh()
        try:
            future = command()
        except Exception as error:
            self._finish(sequence, success, operation_id, error)
            return
        future.add_done_callback(
            lambda completed: self._dispatch(
                lambda: self._complete(sequence, success, operation_id, completed)
            )
        )

    def _complete(
        self, sequence: int, success: str, operation_id: str | None, future: Future[None]
    ) -> None:
        if self._closed:
            return
        cancelled = future.cancelled()
        error = None if cancelled else future.exception()
        self._finish(sequence, success, operation_id, error, cancelled=cancelled)

    def _finish(
        self,
        sequence: int,
        success: str,
        operation_id: str | None,
        error: BaseException | None,
        *,
        cancelled: bool = False,
    ) -> None:
        self._pending.pop(sequence, None)
        if cancelled:
            self._diagnostics.changed("completion", "cancelled")
        elif error is not None:
            self._diagnostics.failed("completion", error, operation_id)
        else:
            self._diagnostics.succeeded("completion", operation_id)
        if sequence == self._latest and not cancelled:
            self._status = success if error is None else None
            self._error = f"Lighting error: {error}" if error is not None else None
        self.refresh()
