# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from __future__ import annotations

import asyncio
import threading
from collections.abc import Coroutine
from concurrent.futures import Future
from typing import Unpack

from common.logging.diagnostics import ComponentLog
from common.logging.structured import current_operation, operation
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
from hardware_io.bluetooth.ble_gatt_transport_if import BleGattTransportIf
from hardware_io.bluetooth.bleak_gatt_transport import (
    BleakGattTransport,
)
from hardware_io.bluetooth.bleak_gatt_transport import (
    BleakUnavailableError as BleakUnavailableError,
)
from protocols.leddmx.leddmx_protocol import LedDmxProtocol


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
        self._state = LightingState()
        self._state_lock = threading.Lock()

        self._lock: asyncio.Lock | None = None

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
            return self._state.updated(
                connected=not self._closed and self._transport.current_state().connected
            )

    def connect(self) -> Future[None]:
        return self._submit(self._connect())

    def disconnect(self) -> Future[None]:
        return self._submit(self._disconnect())

    def close(self) -> None:
        if self._closed:
            return

        try:
            self.disconnect().result(timeout=2.0)
        except Exception as error:
            self._diagnostics.failed("close", error)

        self._closed = True
        if self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)

        if self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(timeout=2.0)

        self._update_state(connected=False)
        self._diagnostics.changed("lifecycle", "closed")

    def set_power(self, enabled: bool) -> Future[None]:
        return self._submit(
            self._write_and_update(
                LedDmxProtocol.power(enabled),
                power_enabled=bool(enabled),
            )
        )

    def set_color(self, color: RgbColor) -> Future[None]:
        return self._submit(
            self._write_and_update(
                LedDmxProtocol.color(color),
                color=color,
            )
        )

    def set_brightness(self, percent: int) -> Future[None]:
        value = max(0, min(percent, 100))
        return self._submit(
            self._write_and_update(
                LedDmxProtocol.brightness(value),
                brightness_percent=value,
            )
        )

    def set_color_temperature(self, percent: int) -> Future[None]:
        value = max(0, min(percent, 100))
        return self._submit(
            self._write_and_update(
                LedDmxProtocol.color_temperature(value),
                color_temperature_percent=value,
            )
        )

    def set_pattern(self, pattern_index: int) -> Future[None]:
        value = max(0, min(pattern_index, 210))
        return self._submit(
            self._write_and_update(
                LedDmxProtocol.pattern(value),
                pattern_index=value,
            )
        )

    def set_music_mode(self, eq_mode: int) -> Future[None]:
        value = max(0, min(eq_mode, 255))
        return self._submit(
            self._write_and_update(
                LedDmxProtocol.mic_eq(value),
                music_mode=value,
            )
        )

    def set_custom_pattern_mode(
        self,
        mode: CustomPatternMode,
    ) -> Future[None]:
        return self._submit(
            self._write_and_update(
                LedDmxProtocol.custom_pattern_mode(mode),
                custom_pattern_mode=mode,
            )
        )

    def set_custom_pattern_direction(
        self,
        is_forward: bool,
    ) -> Future[None]:
        return self._submit(
            self._write_and_update(
                LedDmxProtocol.custom_pattern_direction(is_forward),
                custom_pattern_forward=bool(is_forward),
            )
        )

    def _submit(self, coroutine: Coroutine[object, object, None]) -> Future[None]:
        if self._closed:
            coroutine.close()
            self._diagnostics.failed("submit", reason="closed")
            future: Future[None] = Future()
            future.set_exception(RuntimeError("lighting controller is closed"))
            return future

        with operation(current_operation()) as operation_id:
            command = self._run_command(coroutine, operation_id)
            try:
                return asyncio.run_coroutine_threadsafe(command, self._loop)
            except Exception as error:
                command.close()
                coroutine.close()
                self._diagnostics.failed("submit", error)
                raise

    async def _run_command(
        self, coroutine: Coroutine[object, object, None], operation_id: str
    ) -> None:
        with self._diagnostics.action("command", operation_id):
            await coroutine

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop_ready.set()
        self._loop.run_forever()

        pending = asyncio.all_tasks(self._loop)
        for task in pending:
            task.cancel()
        if pending:
            self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        self._loop.close()

    async def _ensure_loop_objects(self) -> None:
        if self._lock is None:
            self._lock = asyncio.Lock()

    async def _connect(self) -> None:
        try:
            await self._transport.connect()
        finally:
            self._update_state(connected=self._transport.current_state().connected)

    async def _disconnect(self) -> None:
        try:
            await self._transport.disconnect()
        finally:
            self._update_state(connected=self._transport.current_state().connected)

    async def _write_and_update(
        self,
        packet: bytes,
        **state_changes: Unpack[LightingStateChanges],
    ) -> None:
        await self._ensure_loop_objects()
        assert self._lock is not None
        async with self._lock:
            await self._write(packet)
            self._update_state(**state_changes)

    def _update_state(self, **changes: Unpack[LightingStateChanges]) -> None:
        with self._state_lock:
            self._state = self._state.updated(**changes)
            connected = self._state.connected
        self._diagnostics.changed("connection", connected)

    async def _write(self, packet: bytes) -> None:
        try:
            await self._transport.write(packet)
        except Exception as error:
            self._diagnostics.failed("write", error)
            raise
        else:
            self._diagnostics.succeeded("write")
        finally:
            self._update_state(connected=self._transport.current_state().connected)
