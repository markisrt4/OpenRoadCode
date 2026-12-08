# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
import subprocess
from pathlib import Path

import pytest

from apps.launchers import waydroid_location_provider
from apps.launchers.waydroid_location_provider import WaydroidLocationProvider
from ui.navigation import GeoPoint

SERIAL = "192.168.240.112:5555"


class Guest:
    model = "WayDroid-arm64-Device"
    tag: str | None = None
    connected = True
    reject_enable = False

    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def run(self, args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        self.commands.append(args)
        if not self.connected:
            raise subprocess.TimeoutExpired(args, 2)
        output = ""
        if args[-1] == "getprop ro.product.model; dumpsys location":
            output = self.model + "\nLocation Providers:\n"
            if self.tag is None:
                output += "  gps provider:\n    allowed=true\n"
            else:
                output += f"  gps provider [mock]:\n    extra attribution tags=[{self.tag}]\n"
        if "add-test-provider" in args:
            self.tag = args[-1]
        if "set-test-provider-enabled" in args and self.reject_enable:
            return subprocess.CompletedProcess(args, 1, "", "Error: unavailable")
        if "remove-test-provider" in args:
            self.tag = None
        return subprocess.CompletedProcess(args, 0, output, "")


@pytest.fixture
def guest(monkeypatch: pytest.MonkeyPatch) -> Guest:
    device = Guest()
    monkeypatch.setattr(waydroid_location_provider.subprocess, "run", device.run)
    return device


def test_identity_is_verified_before_mutation(guest: Guest) -> None:
    provider = WaydroidLocationProvider(SERIAL)
    guest.model = "Samsung phone"
    with pytest.raises(RuntimeError, match="not Waydroid"):
        provider.send_location(GeoPoint(0, 0), 50)
    assert len(guest.commands) == 1


def test_preserves_different_mock_provider_even_if_replaced_after_our_first_fix(guest: Guest) -> None:
    provider = WaydroidLocationProvider(SERIAL)
    provider.send_location(GeoPoint(0, 0), 50)
    guest.tag = "other"
    with pytest.raises(RuntimeError, match="Another application"):
        provider.send_location(GeoPoint(0, 0), 50)
    provider.clear_location()
    assert guest.tag == "other"
    assert not any("remove-test-provider" in args for args in guest.commands)
    assert sum("set-test-provider-location" in args for args in guest.commands) == 1
    assert all(args[:3] == ["adb", "-s", SERIAL] for args in guest.commands)


def test_recovery_recreates_provider_after_restart_and_revalidates_cleanup(guest: Guest) -> None:
    provider = WaydroidLocationProvider(SERIAL)
    provider.send_location(GeoPoint(0, 0), 50)
    guest.connected = False
    with pytest.raises(RuntimeError, match="connection failed"):
        provider.clear_location()
    guest.connected = True
    guest.tag = None
    provider.send_location(GeoPoint(0, 0), 50)
    provider.clear_location()
    assert sum("add-test-provider" in args for args in guest.commands) == 2
    assert guest.tag is None


def test_failed_enable_releases_provider_and_retries(guest: Guest) -> None:
    provider = WaydroidLocationProvider(SERIAL)
    guest.reject_enable = True
    with pytest.raises(RuntimeError, match="rejected"):
        provider.send_location(GeoPoint(0, 0), 50)
    assert guest.tag is None
    guest.reject_enable = False
    provider.send_location(GeoPoint(0, 0), 50)
    assert guest.tag is not None


def test_consent_and_serial_are_read_after_startup(
    guest: Guest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "location.json"
    monkeypatch.setattr(waydroid_location_provider, "configuration_path", lambda: config)
    provider = WaydroidLocationProvider.from_config()
    with pytest.raises(RuntimeError, match="not configured"):
        provider.send_location(GeoPoint(0, 0), 50)
    assert guest.commands == []
    config.write_text(f'{{"enabled": true, "serial": "{SERIAL}"}}')
    provider.send_location(GeoPoint(0, 0), 50)
    config.unlink()
    with pytest.raises(RuntimeError, match="not configured"):
        provider.send_location(GeoPoint(0, 0), 50)
    assert guest.tag is None
