# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Hardware-free command execution against a scripted GATT transport."""

import asyncio
from threading import Event, Thread

import pytest

from controllers.lighting import LedDmxBluetoothController, RgbColor
from hardware_io.bluetooth.ble_gatt_transport_if import BleGattState, BleGattStatus
from protocols.leddmx.leddmx_protocol import LedDmxProtocol
from ui.lighting import LightingConnection, LightingMode


class RecordingTransport:
    def __init__(self) -> None:
        self.state = BleGattState()
        self.packet_log: list[bytes | str] = []
        self.block_next = False
        self.fail_next = False
        self.started = Event()
        self.gate: asyncio.Event | None = None

    def current_state(self) -> BleGattState:
        return self.state

    async def connect(self) -> None:
        self.packet_log.append("connect")
        self.state = BleGattState(
            BleGattStatus.CONNECTED,
            address="fake",
            generation=self.state.generation + 1,
        )

    async def disconnect(self) -> None:
        self.packet_log.append("disconnect")
        self.state = BleGattState(generation=self.state.generation)

    async def write(self, data: bytes) -> None:
        self.packet_log.append(data)
        if self.block_next:
            self.block_next = False
            self.gate = asyncio.Event()
            self.started.set()
            await self.gate.wait()
        if self.fail_next:
            self.fail_next = False
            raise OSError("failed write")

    def release(self, controller: LedDmxBluetoothController) -> None:
        assert self.gate is not None
        controller._loop.call_soon_threadsafe(self.gate.set)


def test_mode_transitions_and_disconnect_preserve_last_commanded_settings() -> None:
    transport = RecordingTransport()
    controller = LedDmxBluetoothController(transport=transport)
    try:
        assert controller.current_state().connection is LightingConnection.DISCONNECTED
        assert controller.current_state().active_mode is LightingMode.UNKNOWN
        controller.connect().result(timeout=2)
        assert controller.current_state().device_address == "fake"
        controller.set_pattern(3).result(timeout=2)
        controller.set_brightness(45).result(timeout=2)
        controller.set_power(False).result(timeout=2)
        controller.set_power(True).result(timeout=2)
        assert controller.current_state().active_mode is LightingMode.BUILTIN_PATTERN

        transport.fail_next = True
        with pytest.raises(OSError, match="failed write"):
            controller.set_color(RgbColor(0, 255, 0)).result(timeout=2)
        assert controller.current_state().active_mode is LightingMode.BUILTIN_PATTERN
        assert controller.current_state().color is None

        controller.set_music_mode(3).result(timeout=2)
        assert controller.current_state().active_mode is LightingMode.DEVICE_MUSIC
        controller.set_color_temperature(70).result(timeout=2)
        assert controller.current_state().active_mode is LightingMode.COLOR_TEMPERATURE
        controller.set_color(RgbColor(0, 255, 0)).result(timeout=2)
        assert controller.current_state().active_mode is LightingMode.STATIC_RGB
        controller.disconnect().result(timeout=2)
        with pytest.raises(RuntimeError, match="Reconnect"):
            controller.set_brightness(20).result(timeout=2)
        assert controller.current_state().brightness_percent == 45
        controller.reconnect().result(timeout=2)
        assert controller.current_state().connected
        assert not controller.current_state().current_settings
        assert controller.current_state().color == RgbColor(0, 255, 0)

        with pytest.raises(TypeError):
            controller.set_brightness(True)
        with pytest.raises(ValueError):
            controller.set_music_mode(256)
    finally:
        controller.close()


def test_slider_requests_coalesce_and_keep_effect_and_connection_barriers() -> None:
    transport = RecordingTransport()
    controller = LedDmxBluetoothController(transport=transport)
    try:
        transport.block_next = True
        first = controller.set_power(True)
        assert transport.started.wait(2)

        superseded = [controller.set_color(RgbColor(index, 0, 0)) for index in range(50)]
        color = controller.set_color(RgbColor(255, 0, 0))
        brightness_first = controller.set_brightness(20)
        brightness = controller.set_brightness(45)
        effect = controller.set_pattern(3)
        after_effect = controller.set_color(RgbColor(0, 255, 0))
        disconnect = controller.disconnect()

        assert all(future.cancelled() for future in superseded)
        assert brightness_first.cancelled()
        transport.release(controller)
        for future in (first, color, brightness, effect, after_effect, disconnect):
            future.result(timeout=2)

        assert transport.packet_log == [
            LedDmxProtocol.power(True),
            LedDmxProtocol.color(RgbColor(255, 0, 0)),
            LedDmxProtocol.brightness(45),
            LedDmxProtocol.pattern(3),
            LedDmxProtocol.color(RgbColor(0, 255, 0)),
            "disconnect",
        ]
        assert controller.current_state().connection is LightingConnection.DISCONNECTED
        assert controller.current_state().active_mode is LightingMode.STATIC_RGB
    finally:
        if transport.gate is not None:
            transport.release(controller)
        controller.close()


def test_shutdown_cancels_unstarted_commands_and_disconnects() -> None:
    transport = RecordingTransport()
    controller = LedDmxBluetoothController(transport=transport)
    controller.connect().result(timeout=2)
    transport.block_next = True
    active = controller.set_power(True)
    assert transport.started.wait(2)
    queued = controller.set_pattern(3)
    cancelled = Event()
    queued.add_done_callback(lambda _: cancelled.set())
    shutdown = Thread(target=controller.close)
    shutdown.start()
    try:
        assert cancelled.wait(2)
        assert queued.cancelled()
        with pytest.raises(RuntimeError, match="closed"):
            controller.set_power(False).result(timeout=2)
    finally:
        transport.release(controller)
        shutdown.join(timeout=3)
    assert not shutdown.is_alive()
    active.result(timeout=2)
    assert transport.packet_log == ["connect", LedDmxProtocol.power(True), "disconnect"]
