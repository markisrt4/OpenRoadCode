# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Hardware-independent Waydroid System tab telemetry."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from controllers.system.android_runtime_sampler import AndroidRuntimeSampler, parse_service


def test_disabled_or_unsupported_never_executes_commands() -> None:
    read = Mock()
    disabled = AndroidRuntimeSampler(False, read=read).sample()
    assert not disabled.enabled
    unsupported = AndroidRuntimeSampler(True, read=read, available=lambda: False).sample()
    assert unsupported.enabled and unsupported.available is False
    read.assert_not_called()


def test_parses_si_resource_units_and_distinguishes_bad_counters() -> None:
    _, metrics = parse_service(
        "ActiveState=active\nExecMainStartTimestampMonotonic=5000000\n"
        "ActiveEnterTimestampMonotonic=7500000\nMemoryCurrent=4096\nCPUUsageNSec=1500000000\n"
        "NRestarts=2\nmalformed"
    )
    assert metrics.startup_seconds == 2.5
    assert metrics.memory_bytes == 4096
    assert metrics.cpu_seconds == 1.5
    assert metrics.restarts == 2
    _, missing = parse_service(
        "ActiveState=activating\nExecMainStartTimestampMonotonic=10\n"
        "ActiveEnterTimestampMonotonic=9\nMemoryCurrent=18446744073709551615\n"
        "CPUUsageNSec=[not set]\nNRestarts=-1"
    )
    assert missing.startup_seconds is None
    assert missing.memory_bytes is None
    assert missing.cpu_seconds is None
    assert missing.restarts is None


def test_missing_units_report_unknown_readiness() -> None:
    read = Mock(return_value="LoadState=not-found\nActiveState=inactive")
    state = AndroidRuntimeSampler(True, read=read, available=lambda: True).sample()
    assert state.available is True
    assert state.adb_ready is None
    assert state.container_state == "unavailable"
    assert "missing" in state.detail


@pytest.mark.parametrize("host_socket_ready", [True, False])
def test_host_audio_uses_native_session_socket_and_default_sink(
    host_socket_ready: bool, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.delenv("PULSE_RUNTIME_PATH", raising=False)
    active = (
        "LoadState=loaded\nActiveState=active\n"
        "StatusText=Waydroid and location transport ready"
    )
    read = Mock(side_effect=[active + "\nMemoryCurrent=10", active + "\nMemoryCurrent=20", "sink"])
    connectable = Mock(return_value=host_socket_ready)
    sampler = AndroidRuntimeSampler(
        True, read=read, available=lambda: True, connectable=connectable
    )
    state = sampler.sample()
    assert state.user_service.memory_bytes == 10
    assert state.container_service.memory_bytes == 20
    assert state.adb_ready is True and state.location_ready is True
    assert state.audio_socket_ready is host_socket_ready
    assert state.host_audio_sink == ("sink" if host_socket_ready else None)
    connectable.assert_called_once_with(tmp_path / "pulse/native")
    if host_socket_ready:
        assert read.call_args.args == (
            "pactl",
            "--server=unix:" + str(tmp_path / "pulse/native"),
            "get-default-sink",
        )
    else:
        assert read.call_count == 2
