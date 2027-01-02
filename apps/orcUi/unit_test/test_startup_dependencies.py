"""! @brief Dependency failures must be diagnosed before importing application composition."""

import builtins
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from apps.orcUi import __main__ as entry
from apps.orcUi.startup_splash import splash_requested
from scripts import dependency_revisions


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
    monkeypatch.setattr(entry, "require_dependencies", Mock())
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
    monkeypatch.setattr(entry, "require_dependencies", Mock())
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
    monkeypatch.setattr(entry, "require_dependencies", Mock())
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
            "LIBMUSICFORGE_SOURCE": "",
            "TERMUX_VERSION": "",
            "PREFIX": "",
        },
    )
    assert result.returncode == 0, result.stdout + result.stderr
    recorded = calls.read_text()
    assert "-m pip install" in recorded
    assert "musicforge.analysis import MusicAnalyzer" in recorded


@pytest.mark.parametrize("local", [False, True])
def test_stale_navigation_revision_stops_before_loading_virtual_flight_controller(
    monkeypatch, capsys, tmp_path, local
):
    from scripts.runtime_dependencies import ROOT

    pin = dependency_revisions.declarations(ROOT)["libnavigationforge"]
    stale = "f" * 40
    old_navigation = Mock(version="0.1.0")
    old_navigation.read_text.return_value = json.dumps(
        {"url": (tmp_path / "stale.whl").as_uri(), "archive_info": {}}
        if local
        else {"url": "https://" + pin.source, "vcs_info": {"vcs": "git", "commit_id": stale}}
    )
    original_distribution = dependency_revisions.metadata.distribution

    def distribution(name):
        if name == pin.name:
            return old_navigation
        return original_distribution(name)

    monkeypatch.setattr(dependency_revisions.metadata, "distribution", distribution)
    monkeypatch.setattr(entry.sys, "argv", ["runOrcUi"])
    display = Mock()
    monkeypatch.setattr(entry, "_require_display", display)
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "apps.orcUi.main" or name.endswith("virtual_flight_controller"):
            pytest.fail(f"Imported {name} before revision verification")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    with pytest.raises(SystemExit) as stopped:
        entry._main()
    assert stopped.value.code == 2
    display.assert_not_called()
    message = capsys.readouterr().err
    for text in (
        pin.name,
        pin.revision,
        "unknown provenance" if local else stale,
        entry.sys.executable,
        "dependency_revisions.py sync",
    ):
        assert text in message
    assert ("--replace-local" in message) == local
    assert "--environment runtime libnavigationforge" in message
    assert "Python (runtime" in message or "selected for runtime" in message
    assert "Traceback" not in message
