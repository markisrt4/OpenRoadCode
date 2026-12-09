"""! @brief Dependency failures must be diagnosed before importing application composition."""

import builtins
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from apps.orcUi import __main__ as entry
from apps.orcUi.startup_splash import splash_requested


@pytest.mark.parametrize(
    "error",
    [
        ModuleNotFoundError("No module named 'musicforge'", name="musicforge"),
        ModuleNotFoundError("No module named 'numpy'", name="numpy"),
        OSError("native analysis dependency unavailable"),
    ],
)
def test_dependency_failure_exits_with_recovery_before_application_import(
    monkeypatch, capsys, error
):
    """! @brief Verify that dependency failure exits with recovery before application import.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    @param capsys Pytest capture fixture used to inspect output streams.
    @param error Failure injected into the tested startup or transport operation.
    """
    monkeypatch.setenv("DISPLAY", ":1")
    monkeypatch.setattr(entry, "_require_display", Mock())
    monkeypatch.setattr(entry.sys, "argv", ["runOrcUi"])
    monkeypatch.setattr(entry.sys, "executable", "/tmp/ORC environment/bin/python")
    monkeypatch.setattr(entry.StartupSplashProcess, "start", Mock(return_value=None))
    monkeypatch.setattr(entry, "import_module", Mock(side_effect=error))
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "apps.orcUi.main":
            raise AssertionError("Application imported before dependency check")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    with pytest.raises(SystemExit) as stopped:
        entry._main()
    assert stopped.value.code == 2
    message = capsys.readouterr().err
    assert "libMusicForge audio analysis is unavailable" in message
    assert (
        "PYTHON='/tmp/ORC environment/bin/python' bash scripts/installers/install_libmusicforge.sh"
        in message
    )
    assert str(error) in message
    assert "Traceback" not in message


def test_incompatible_analysis_api_is_reported_as_dependency_problem(monkeypatch, capsys):
    """! @brief Verify that incompatible analysis API is reported as dependency problem.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    @param capsys Pytest capture fixture used to inspect output streams.
    """
    monkeypatch.setattr(
        entry, "import_module", lambda name: SimpleNamespace(MusicAnalyzer=object())
    )
    with pytest.raises(SystemExit):
        entry._require_musicforge()
    assert "MusicAnalyzerIf" in capsys.readouterr().err


def test_complete_analysis_api_allows_startup(monkeypatch):
    """! @brief Verify that complete analysis API allows startup.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    analysis = SimpleNamespace(
        **{
            name: object()
            for name in (
                "MusicAnalyzer",
                "MusicAnalyzerIf",
                "MusicAnalysisState",
                "PercussionActivity",
            )
        }
    )
    loader = Mock(return_value=analysis)
    monkeypatch.setattr(entry, "import_module", loader)
    entry._require_musicforge()
    loader.assert_called_once_with("musicforge.analysis")


def test_help_remains_available_without_musicforge(monkeypatch, capsys):
    """! @brief Verify that help remains available without MusicForge.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    @param capsys Pytest capture fixture used to inspect output streams.
    """
    monkeypatch.setenv("DISPLAY", ":1")
    monkeypatch.setattr(entry.sys, "argv", ["runOrcUi", "--help"])
    check = Mock(side_effect=AssertionError("Help should not load audio analysis"))
    monkeypatch.setattr(entry, "_require_musicforge", check)
    with pytest.raises(SystemExit) as stopped:
        entry._main()
    assert stopped.value.code == 0
    assert "usage:" in capsys.readouterr().out
    check.assert_not_called()


def test_opt_in_splash_starts_before_dependencies_and_closes_when_ready(monkeypatch):
    """! @brief Verify that opt in splash starts before dependencies and closes when ready.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    monkeypatch.setenv("DISPLAY", ":1")
    monkeypatch.setattr(entry, "_require_display", Mock())
    monkeypatch.setattr(entry.sys, "argv", ["runOrcUi", "--splash"])
    splash = Mock()
    start = Mock(return_value=splash)
    monkeypatch.setattr(entry.StartupSplashProcess, "start", start)
    monkeypatch.setattr(entry, "_require_musicforge", lambda: start.assert_called_once_with())

    def run(*, startup_started_at, on_ui_ready):
        on_ui_ready()
        splash.finish.assert_called_once_with()

    monkeypatch.setattr("apps.orcUi.main.main", run)
    entry._main()


def test_splash_defaults_on_linux_but_preserves_termux_and_cli_overrides(monkeypatch):
    """! @brief Verify that splash defaults on Linux but preserves Termux and cli overrides.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    monkeypatch.setattr(entry.sys, "platform", "linux")
    assert splash_requested([], {})
    assert not splash_requested(["--no-splash"], {})
    assert not splash_requested([], {"TERMUX_VERSION": "0.118"})
    assert splash_requested(["--splash"], {"TERMUX_VERSION": "0.118"})
    assert not splash_requested(["--splash", "--no-splash"], {})


def test_opt_in_splash_receives_startup_failure(monkeypatch):
    """! @brief Verify that opt in splash receives startup failure.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    monkeypatch.setenv("DISPLAY", ":1")
    monkeypatch.setattr(entry, "_require_display", Mock())
    monkeypatch.setattr(entry.sys, "argv", ["runOrcUi", "--splash"])
    splash = Mock()
    monkeypatch.setattr(entry.StartupSplashProcess, "start", Mock(return_value=splash))
    monkeypatch.setattr(
        entry, "_require_musicforge", Mock(side_effect=RuntimeError("Startup failed"))
    )

    with pytest.raises(RuntimeError, match="Startup failed"):
        entry._main()

    splash.finish.assert_any_call("Startup failed")


def test_musicforge_installer_uses_explicit_python_without_running_real_pip(tmp_path):
    """! @brief Verify that MusicForge installer uses explicit python without running real pip.
    @param tmp_path Isolated directory for temporary files created by the test.
    """
    import os
    import subprocess
    from pathlib import Path

    interpreter = tmp_path / "selected python"
    calls = tmp_path / "calls.txt"
    interpreter.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$ORC_PYTHON_CALLS"\n')
    interpreter.chmod(0o755)
    script = Path(__file__).resolve().parents[3] / "scripts/installers/install_libmusicforge.sh"
    result = subprocess.run(
        ["bash", str(script)],
        capture_output=True,
        text=True,
        timeout=10,
        env={
            **os.environ,
            "PYTHON": str(interpreter),
            "ORC_PYTHON_CALLS": str(calls),
            "LIBMUSICFORGE_SOURCE": "git+https://example.invalid/fixture.git",
            "PREFIX": "",
        },
    )
    assert result.returncode == 0, result.stdout + result.stderr
    recorded = calls.read_text()
    assert "-m pip install" in recorded
    assert "musicforge.analysis import MusicAnalyzer" in recorded
