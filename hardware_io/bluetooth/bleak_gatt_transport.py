# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from threading import Lock
from typing import TYPE_CHECKING

from common.logging.diagnostics import ComponentLog
from hardware_io.bluetooth.ble_gatt_transport_if import (
    BleGattState,
    BleGattStatus,
    BleGattTransportIf,
)

if TYPE_CHECKING:
    from bleak import BleakClient as BleakClientType
    from bleak import BleakScanner as BleakScannerType
    from bleak.backends.device import BLEDevice
    from bleak.backends.scanner import AdvertisementData

BleakClient: type[BleakClientType] | None
BleakScanner: type[BleakScannerType] | None
try:
    from bleak import BleakClient as _BleakClient
    from bleak import BleakScanner as _BleakScanner
except ImportError:  # pragma: no cover
    BleakClient = None
    BleakScanner = None
else:
    BleakClient = _BleakClient
    BleakScanner = _BleakScanner


class BleakUnavailableError(RuntimeError):
    """Raised when the Bleak-backed transport cannot be constructed."""


class BleakGattTransport(BleGattTransportIf):
    """Bleak implementation for one independently owned GATT connection."""

    def __init__(
        self,
        *,
        characteristic_uuid: str,
        address: str | None = None,
        excluded_service_uuids: tuple[str, ...] = (),
        excluded_name_fragments: tuple[str, ...] = (),
        write_with_response: bool = False,
        command_delay_seconds: float = 0.05,
        reconnect_delay_seconds: float = 0.25,
        scan_timeout_seconds: float = 15.0,
        connect_timeout_seconds: float = 8.0,
        state_callback: Callable[[BleGattState], None] | None = None,
        diagnostics: ComponentLog | None = None,
    ) -> None:
        if BleakClient is None or BleakScanner is None:
            raise BleakUnavailableError("bleak is not installed. Install with: pip install bleak")

        self._characteristic_uuid = characteristic_uuid.lower()
        self._address = address.strip() if address and address.strip() else None
        self._excluded_service_uuids = {value.lower() for value in excluded_service_uuids}
        self._excluded_name_fragments = tuple(value.lower() for value in excluded_name_fragments)
        self._write_with_response = write_with_response
        self._command_delay_seconds = command_delay_seconds
        self._reconnect_delay_seconds = reconnect_delay_seconds
        self._scan_timeout_seconds = scan_timeout_seconds
        self._connect_timeout_seconds = connect_timeout_seconds
        self._state_callback = state_callback
        self._diagnostics = diagnostics
        self._client: BleakClientType | None = None
        self._lock: asyncio.Lock | None = None
        self._state = BleGattState(address=self._address)
        self._state_lock = Lock()
        self._intentional_disconnect = False
        self._resolved_address = self._address
        self._resolved_name: str | None = None
        self._connection_generation = 0

    def current_state(self) -> BleGattState:
        with self._state_lock:
            return self._state

    async def connect(self) -> None:
        await self._ensure_lock()
        assert self._lock is not None
        async with self._lock:
            self._set_state(BleGattStatus.CONNECTING)
            try:
                await self._connect_unlocked()
            except Exception as exc:
                self._set_state(BleGattStatus.ERROR, error=str(exc))
                raise

    async def disconnect(self) -> None:
        await self._ensure_lock()
        assert self._lock is not None
        async with self._lock:
            try:
                await self._disconnect_client_unlocked()
            except Exception as exc:
                self._set_state(BleGattStatus.ERROR, error=str(exc))
                raise
            else:
                self._set_state(BleGattStatus.DISCONNECTED)

    async def write(self, data: bytes) -> None:
        await self._ensure_lock()
        assert self._lock is not None
        async with self._lock:
            try:
                await self._connect_unlocked()
                await self._write_unlocked(data)
            except Exception as exc:
                if self._diagnostics is not None:
                    self._diagnostics.failed("write", exc)
                    self._diagnostics.emit(logging.DEBUG, "reconnecting")
                self._set_state(BleGattStatus.RECONNECTING)
                try:
                    await self._disconnect_client_unlocked()
                    await asyncio.sleep(self._reconnect_delay_seconds)
                    await self._connect_unlocked()
                    await self._write_unlocked(data)
                except Exception as exc:
                    self._set_state(BleGattStatus.ERROR, error=str(exc))
                    raise
            if self._client is None or not self._client.is_connected:
                self._set_state(BleGattStatus.RECONNECTING)
                raise RuntimeError("BLE connection lost during write")
            self._set_state(BleGattStatus.CONNECTED)
            if self._command_delay_seconds > 0:
                await asyncio.sleep(self._command_delay_seconds)

    async def _ensure_lock(self) -> None:
        if self._lock is None:
            self._lock = asyncio.Lock()

    async def _connect_unlocked(self) -> None:
        if self._client is not None and self._client.is_connected:
            self._set_state(BleGattStatus.CONNECTED)
            return
        client = (
            await self._connect_address()
            if self._address is not None
            else await self._discover_target()
        )
        self._client = client
        self._connection_generation += 1
        self._set_state(BleGattStatus.CONNECTED)

    async def _connect_address(self) -> BleakClientType:
        assert self._address is not None
        client = self._new_client(self._address)
        try:
            await client.connect()
            if not self._has_target_characteristic(client):
                raise RuntimeError(
                    f"Device {self._address} does not expose characteristic "
                    f"{self._characteristic_uuid}"
                )
        except BaseException:
            if client.is_connected:
                await client.disconnect()
            raise
        self._resolved_address = self._address
        return client

    async def _discover_target(self) -> BleakClientType:
        assert BleakScanner is not None
        discovered = await BleakScanner.discover(
            return_adv=True, timeout=self._scan_timeout_seconds
        )
        candidates = [
            (device, advertisement)
            for device, advertisement in discovered.values()
            if not self._is_excluded(device, advertisement)
        ]
        candidates.sort(key=lambda item: getattr(item[1], "rssi", -999), reverse=True)
        errors: list[str] = []
        for device, advertisement in candidates:
            name = device.name or getattr(advertisement, "local_name", None) or "unnamed"
            client = self._new_client(device)
            try:
                await client.connect()
                if self._has_target_characteristic(client):
                    self._resolved_address = device.address
                    self._resolved_name = device.name or getattr(advertisement, "local_name", None)
                    if self._diagnostics is not None:
                        self._diagnostics.emit(logging.DEBUG, "device_found")
                    return client
                await client.disconnect()
                errors.append(f"{device.address} ({name}): characteristic absent")
            except (Exception, asyncio.CancelledError) as exc:
                try:
                    if client.is_connected:
                        await client.disconnect()
                except Exception:
                    pass
                if isinstance(exc, asyncio.CancelledError):
                    raise
                errors.append(f"{device.address} ({name}): {exc}")
        details = "; ".join(errors[:8]) or "no BLE candidates discovered"
        raise RuntimeError(
            f"No BLE device exposed characteristic {self._characteristic_uuid}. Tried: {details}"
        )

    def _new_client(self, device: BLEDevice | str) -> BleakClientType:
        assert BleakClient is not None
        return BleakClient(
            device,
            timeout=self._connect_timeout_seconds,
            disconnected_callback=self._on_disconnected,
        )

    def _has_target_characteristic(self, client: BleakClientType) -> bool:
        return any(
            characteristic.uuid.lower() == self._characteristic_uuid
            for service in client.services
            for characteristic in service.characteristics
        )

    def _is_excluded(self, device: BLEDevice, advertisement: AdvertisementData) -> bool:
        name = (device.name or getattr(advertisement, "local_name", None) or "").lower()
        services = {value.lower() for value in getattr(advertisement, "service_uuids", ())}
        return any(fragment in name for fragment in self._excluded_name_fragments) or bool(
            services & self._excluded_service_uuids
        )

    async def _write_unlocked(self, data: bytes) -> None:
        if self._client is None:
            raise RuntimeError("BLE transport is not connected")
        await self._client.write_gatt_char(
            self._characteristic_uuid, data, response=self._write_with_response
        )

    async def _disconnect_client_unlocked(self) -> None:
        client = self._client
        if client is not None and client.is_connected:
            self._intentional_disconnect = True
            try:
                await client.disconnect()
            finally:
                self._intentional_disconnect = False
        self._client = None

    def _on_disconnected(self, client: BleakClientType) -> None:
        if client is not self._client:
            return
        self._client = None
        if self._intentional_disconnect:
            self._set_state(BleGattStatus.DISCONNECTED)
        else:
            self._set_state(BleGattStatus.RECONNECTING, error="Bluetooth connection was lost")

    def _set_state(self, status: BleGattStatus, *, error: str | None = None) -> None:
        state = BleGattState(
            status=status,
            address=self._resolved_address,
            last_error=error,
            device_name=self._resolved_name,
            generation=self._connection_generation,
        )
        with self._state_lock:
            self._state = state
        if self._state_callback is not None:
            self._state_callback(state)
