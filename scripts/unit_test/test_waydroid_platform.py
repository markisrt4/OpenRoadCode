# SPDX-License-Identifier: MIT
"""Regression coverage for Waydroid host kernel preflight."""

import pytest

from forge_platform.android import provisioning

from scripts import waydroid_platform


@pytest.mark.parametrize("architecture", ["aarch64", "x86_64"])
def test_supported_kernel(architecture: str) -> None:
    waydroid_platform.validate_kernel(architecture, 4096)


@pytest.mark.parametrize("page_size", [16384, 65536])
def test_incompatible_arm_kernel(page_size: int) -> None:
    with pytest.raises(RuntimeError, match="4096-byte pages"):
        waydroid_platform.validate_kernel("aarch64", page_size)


def test_unsupported_architecture() -> None:
    with pytest.raises(RuntimeError, match="architecture"):
        waydroid_platform.validate_kernel("armv7l", 4096)


@pytest.mark.parametrize("page_size", [-1, 0])
def test_invalid_page_size(monkeypatch: pytest.MonkeyPatch, page_size: int) -> None:
    monkeypatch.setattr(provisioning.os, "sysconf", lambda _: page_size)
    with pytest.raises(RuntimeError, match="Unable to determine"):
        waydroid_platform.check_host_kernel()


def test_failed_page_size_query(monkeypatch: pytest.MonkeyPatch) -> None:
    def unavailable(_name: str) -> int:
        raise OSError("unavailable")

    monkeypatch.setattr(provisioning.os, "sysconf", unavailable)
    with pytest.raises(RuntimeError, match="Unable to determine"):
        waydroid_platform.check_host_kernel()


def test_running_kernel_is_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(provisioning.platform, "machine", lambda: "aarch64")
    monkeypatch.setattr(provisioning.os, "sysconf", lambda _: 16384)
    with pytest.raises(RuntimeError, match="16384"):
        waydroid_platform.check_host_kernel()
