# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from __future__ import annotations

import asyncio
import threading
from collections.abc import Awaitable, Callable
from concurrent.futures import Future
from typing import Unpack

from common.logging.diagnostics import ComponentLog
from common.logging.structured import current_operation, operation
from controllers.lighting.command_queue import LightingCommandQueue
from controllers.lighting.lighting_capabilities import LEDDMX_CAPABILITIES
from controllers.lighting.lighting_controller_if import LightingControllerIf
from controllers.lighting.lighting_types import (
    CustomPatternMode,
    LightingState,
    LightingStateChanges,
    RgbColor,
)
from controllers.lighting.parsers.leddmx_config_parser import (
    LedDmxBluetoothConfig,
    load_leddmx_config,
)
from hardware_io.bluetooth.ble_gatt_transport_if import BleGattStatus, BleGattTransportIf
from hardware_io.bluetooth.bleak_gatt_transport import (
    BleakGattTransport,
)
from hardware_io.bluetooth.bleak_gatt_transport import (
    BleakUnavailableError as BleakUnavailableError,
)
from protocols.leddmx.leddmx_protocol import LedDmxProtocol
from ui.lighting.lighting_values import (
    LightingConnection,
    LightingMode,
    LightingOperation,
    validate_integer,
)

_CONNECTION = {
    BleGattStatus.DISCONNECTED: LightingConnection.DISCONNECTED,
    BleGattStatus.CONNECTING: LightingConnection.CONNECTING,
    BleGattStatus.CONNECTED: LightingConnection.CONNECTED,
    BleGattStatus.RECONNECTING: LightingConnection.RECONNECTING,
    BleGattStatus.ERROR: LightingConnection.FAILED,
}


class LedDmxBluetoothController(LightingControllerIf):
    """Persistent LEDDMX BLE controller with its own asyncio event loop.

    Some LEDDMX-style controllers do not advertise useful service UUIDs. So the
    auto-discovery path scans nearby BLE devices, skips obvious non-targets, then
    briefly connects to candidates and checks whether the FFE1 write
    characteristic exists after GATT discovery.
    """

    def __init__(
        self,
        address: str | None = None,
        *,
        config: LedDmxBluetoothConfig | None = None,
        transport: BleGattTransportIf | None = None,
    ) -> None:
        self._diagnostics = ComponentLog("lighting.bluetooth", "lighting")
        adapter_config = config or load_leddmx_config()
        self._transport = (
            transport
            if transport is not None
            else BleakGattTransport(
                address=address,
                characteristic_uuid=adapter_config.characteristic_uuid,
                excluded_service_uuids=tuple(adapter_config.excluded_service_uuids),
                excluded_name_fragments=tuple(adapter_config.excluded_name_fragments),
                write_with_response=adapter_config.write_with_response,
                command_delay_seconds=adapter_config.command_delay_seconds,
                reconnect_delay_seconds=adapter_config.reconnect_delay_seconds,
                scan_timeout_seconds=adapter_config.scan_timeout_seconds,
                connect_timeout_seconds=adapter_config.candidate_connect_timeout_seconds,
                diagnostics=self._diagnostics,
            )
        )

        self._loop = asyncio.new_event_loop()
        self._loop_ready = threading.Event()
        self._closed = False
        self._state = LightingState(capabilities=LEDDMX_CAPABILITIES, device_address=address)
        self._disconnecting = False
        self._writes_enabled = True
        self._last_write_generation: int | None = None
        self._commands = LightingCommandQueue(self._loop)
        self._state_lock = threading.Lock()

        self._thread = threading.Thread(
            target=self._run_loop,
            name="LedDmxBleLoop",
            daemon=True,
        )
        with self._diagnostics.action("loop_start"):
            try:
                self._thread.start()
            except Exception:
                self._loop.close()
                raise
        if not self._loop_ready.wait(timeout=5.0):
            self._diagnostics.failed("loop_ready", reason="timeout")

    @property
    def is_connected(self) -> bool:
        return self.current_state().connected

    def current_state(self) -> LightingState:
        with self._state_lock:
            transport = self._transport.current_state()
            connection = _CONNECTION[transport.status]
            if self._closed:
                connection = LightingConnection.DISCONNECTED
            elif self._disconnecting:
                connection = LightingConnection.DISCONNECTING
            return self._state.updated(
                connected=connection is LightingConnection.CONNECTED,
                connection=connection,
                device_address=transport.address or self._state.device_address,
                connection_error=transport.last_error,
                device_name=transport.device_name,
                current_settings=self._last_write_generation == transport.generation,
            )

    def connect(self) -> Future[None]:
        return self._submit(self._connect)

    def disconnect(self) -> Future[None]:
        return self._submit(self._disconnect)

    def reconnect(self) -> Future[None]:
        return self._submit(self._reconnect)

    async def _reconnect(self) -> None:
        await self._disconnect()
        await self._connect()

    def close(self) -> None:
        with self._state_lock:
            if self._closed:
                return
            self._closed = True

        finalizer = self._commands.shutdown(self._disconnect)
        if threading.current_thread() is self._thread:
            finalizer.add_done_callback(lambda _: self._loop.stop())
            return
        try:
            finalizer.result(timeout=2.0)
        except Exception as error:
            self._diagnostics.failed("close", error)
        finally:
            if self._loop.is_running():
                self._loop.call_soon_threadsafe(self._loop.stop)
            if self._thread.is_alive():
                self._thread.join(timeout=2.0)
        self._diagnostics.changed("lifecycle", "closed")

    def set_power(self, enabled: bool) -> Future[None]:
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a boolean")
        return self._command(LedDmxProtocol.power(enabled), power_enabled=enabled)

    def set_color(self, color: RgbColor) -> Future[None]:
        if not isinstance(color, RgbColor):
            raise TypeError("color must be a lighting color")
        return self._command(
            LedDmxProtocol.color(color),
            LightingOperation.COLOR,
            color=color,
            active_mode=LightingMode.STATIC_RGB,
        )

    def set_brightness(self, percent: int) -> Future[None]:
        validate_integer("percent", percent, 100)
        return self._command(
            LedDmxProtocol.brightness(percent),
            LightingOperation.BRIGHTNESS,
            brightness_percent=percent,
        )

    def set_color_temperature(self, percent: int) -> Future[None]:
        validate_integer("percent", percent, 100)
        return self._command(
            LedDmxProtocol.color_temperature(percent),
            color_temperature_percent=percent,
            active_mode=LightingMode.COLOR_TEMPERATURE,
        )

    def set_pattern(self, pattern_index: int) -> Future[None]:
        validate_integer("pattern_index", pattern_index, 210)
        return self._command(
            LedDmxProtocol.pattern(pattern_index),
            pattern_index=pattern_index,
            active_mode=LightingMode.BUILTIN_PATTERN if pattern_index else LightingMode.EFFECT_OFF,
        )

    def set_music_mode(self, eq_mode: int) -> Future[None]:
        validate_integer("eq_mode", eq_mode, 255)
        return self._command(
            LedDmxProtocol.mic_eq(eq_mode),
            music_mode=eq_mode,
            active_mode=LightingMode.DEVICE_MUSIC if eq_mode else LightingMode.EFFECT_OFF,
        )

    def set_custom_pattern_mode(self, mode: CustomPatternMode) -> Future[None]:
        if not isinstance(mode, CustomPatternMode):
            raise TypeError("invalid custom pattern mode")
        return self._command(
            LedDmxProtocol.custom_pattern_mode(mode),
            custom_pattern_mode=mode,
            active_mode=(
                LightingMode.EFFECT_OFF
                if mode is CustomPatternMode.OFF
                else LightingMode.CUSTOM_PATTERN
            ),
        )

    def set_custom_pattern_direction(self, is_forward: bool) -> Future[None]:
        if not isinstance(is_forward, bool):
            raise TypeError("is_forward must be a boolean")
        return self._command(
            LedDmxProtocol.custom_pattern_direction(is_forward),
            custom_pattern_forward=is_forward,
        )

    def _command(
        self,
        packet: bytes,
        key: LightingOperation | None = None,
        **changes: Unpack[LightingStateChanges],
    ) -> Future[None]:
        return self._submit(lambda: self._write_and_update(packet, **changes), key)

    def _submit(
        self,
        command: Callable[[], Awaitable[None]],
        key: LightingOperation | None = None,
    ) -> Future[None]:
        with operation(current_operation()) as operation_id:
            return self._commands.submit(command, operation_id, key)

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop_ready.set()
        self._loop.run_forever()

        pending = asyncio.all_tasks(self._loop)
        for task in pending:
            task.cancel()
        if pending:
            self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        self._commands.cancel_pending()
        if self._closed and self._transport.current_state().connected:
            try:
                self._loop.run_until_complete(asyncio.wait_for(self._disconnect(), timeout=1.0))
            except Exception as error:
                self._diagnostics.failed("disconnect", error)
        self._loop.close()

    async def _connect(self) -> None:
        self._writes_enabled = True
        await self._transport.connect()

    async def _disconnect(self) -> None:
        self._writes_enabled = False
        with self._state_lock:
            self._disconnecting = True
        try:
            await self._transport.disconnect()
        finally:
            with self._state_lock:
                self._disconnecting = False

    async def _write_and_update(
        self,
        packet: bytes,
        **state_changes: Unpack[LightingStateChanges],
    ) -> None:
        with self._diagnostics.action("command", current_operation()):
            if not self._writes_enabled:
                raise RuntimeError("Reconnect lighting before sending commands")
            try:
                await self._transport.write(packet)
            except Exception as error:
                self._diagnostics.failed("write", error)
                raise
            self._diagnostics.succeeded("write")
            generation = self._transport.current_state().generation
            with self._state_lock:
                self._state = self._state.updated(**state_changes)
                self._last_write_generation = generation
