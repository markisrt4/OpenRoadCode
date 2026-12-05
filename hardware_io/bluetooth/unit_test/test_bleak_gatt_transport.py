# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Exercise the GATT lifecycle without Bluetooth hardware."""

import asyncio
from unittest.mock import AsyncMock, Mock, patch

import pytest

from hardware_io.bluetooth import bleak_gatt_transport as gatt
from hardware_io.bluetooth.ble_gatt_transport_if import BleGattStatus


def test_retry_and_stale_callback() -> None:
    async def scenario() -> None:
        first, second = Mock(), Mock()
        for client in (first, second):
            client.is_connected = True
            client.connect = AsyncMock()
            client.disconnect = AsyncMock()
            client.write_gatt_char = AsyncMock()
        first.write_gatt_char.side_effect = OSError("lost")
        with (
            patch.object(gatt, "BleakClient", side_effect=[first, second]),
            patch.object(gatt, "BleakScanner", Mock()),
            patch.object(gatt.BleakGattTransport, "_has_target_characteristic", return_value=True),
        ):
            transport = gatt.BleakGattTransport(
                characteristic_uuid="ffe1",
                address="test",
                command_delay_seconds=0,
                reconnect_delay_seconds=0,
            )
            await transport.write(b"test")
            first.disconnect.assert_awaited_once()
            second.write_gatt_char.assert_awaited_once()
            transport._on_disconnected(first)
            assert transport.current_state().connected
            await transport.disconnect()
            assert transport.current_state().status is BleGattStatus.DISCONNECTED

    asyncio.run(scenario())


def test_connection_failure_is_reported() -> None:
    async def scenario() -> None:
        client = Mock(is_connected=False)
        client.connect = AsyncMock(side_effect=OSError("offline"))
        with (
            patch.object(gatt, "BleakClient", return_value=client),
            patch.object(gatt, "BleakScanner", Mock()),
        ):
            transport = gatt.BleakGattTransport(
                characteristic_uuid="ffe1",
                address="test",
                reconnect_delay_seconds=0,
            )
            with pytest.raises(OSError):
                await transport.write(b"test")
            assert transport.current_state().status is BleGattStatus.ERROR

    asyncio.run(scenario())
