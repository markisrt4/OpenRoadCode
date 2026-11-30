# SPDX-License-Identifier: MIT
"""Exercise read-only diagnostics without touching the host runtime."""

import subprocess
from unittest.mock import Mock

import pytest

from scripts import waydroid_diagnostics as diagnostics


@pytest.mark.parametrize("error", [FileNotFoundError("missing"), subprocess.TimeoutExpired("x", 8)])
def test_unavailable_probe(monkeypatch, error):
    monkeypatch.setattr(diagnostics.subprocess, "run", Mock(side_effect=error))
    assert diagnostics.probe(("x",)).startswith("Unavailable:")


def test_probe_preserves_failure_and_bounds_output(monkeypatch):
    run = Mock(return_value=subprocess.CompletedProcess(["x"], 1, "a" * 20000, "failure"))
    monkeypatch.setattr(diagnostics.subprocess, "run", run)
    result = diagnostics.probe(("x",))
    assert result.startswith("Exit: 1")
    assert result.endswith("failure")
    assert len(result.split("\n", 1)[1]) == diagnostics.MAX_OUTPUT
    assert run.call_args.kwargs["timeout"] == 8


def test_tail_reads_only_recent_bytes(tmp_path):
    path = tmp_path / "log"
    path.write_bytes(b"a" * 20000 + b"end")
    result = diagnostics.tail(path)
    assert len(result) == diagnostics.MAX_OUTPUT
    assert result.endswith("end")


@pytest.mark.parametrize("include_logs", [False, True])
def test_snapshot_log_opt_in(monkeypatch, tmp_path, capsys, include_logs):
    vm = Mock(runtime=tmp_path, display="wayland-orc", log_dir=tmp_path)
    vm.display_ready.side_effect = RuntimeError("unavailable")
    monkeypatch.setattr(diagnostics, "WaydroidVM", lambda: vm)
    probe = Mock(return_value="test")
    tail = Mock(return_value="private log")
    monkeypatch.setattr(diagnostics, "probe", probe)
    monkeypatch.setattr(diagnostics, "tail", tail)
    diagnostics.collect(include_logs=include_logs)
    commands = [call.args[0] for call in probe.call_args_list]
    assert any("lxc-info" in command for command in commands)
    assert any("logcat" in command for command in commands) is include_logs
    assert any("journalctl" in command for command in commands) is include_logs
    assert not any("start" in command or "restart" in command for command in commands)
    assert tail.called is include_logs
    assert "Compositor check unavailable" in capsys.readouterr().out
