# SPDX-License-Identifier: MIT
"""Hardware-independent graphical startup regression tests."""

import subprocess
import sys
import tkinter as tk
from unittest.mock import Mock, patch

import pytest

from apps.orcUi.__main__ import _main, _require_display
from apps.orcUi.display_connection import (
    DisplayUnavailableError,
    create_display_root,
)


def test_missing_display(monkeypatch, capsys) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)

    with patch("apps.orcUi.__main__.subprocess.run") as probe:
        with pytest.raises(SystemExit) as error:
            _require_display()

    assert error.value.code == 2
    probe.assert_not_called()
    assert "DISPLAY is not set" in capsys.readouterr().err


def test_unreachable_display(monkeypatch, capsys) -> None:
    monkeypatch.setenv("DISPLAY", ":9876")
    result = subprocess.CompletedProcess(
        args=[],
        returncode=1,
        stdout="",
        stderr="TclError: couldn't connect to display",
    )

    with patch("apps.orcUi.__main__.subprocess.run", return_value=result):
        with pytest.raises(SystemExit) as error:
            _require_display()

    assert error.value.code == 2
    assert "startup cancelled" in capsys.readouterr().err


def test_reachable_display(monkeypatch) -> None:
    monkeypatch.setenv("DISPLAY", ":1")
    result = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")

    with patch("apps.orcUi.__main__.subprocess.run", return_value=result) as probe:
        _require_display()

    assert probe.call_args.kwargs["timeout"] == 5


def test_display_probe_timeout(monkeypatch, capsys) -> None:
    monkeypatch.setenv("DISPLAY", ":1")

    with patch(
        "apps.orcUi.__main__.subprocess.run",
        side_effect=subprocess.TimeoutExpired("Tk", 5),
    ):
        with pytest.raises(SystemExit) as error:
            _require_display()

    assert error.value.code == 2
    assert "startup cancelled" in capsys.readouterr().err


def test_help_does_not_require_display(monkeypatch) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setattr(sys, "argv", ["orcUi", "--help"])

    with patch("apps.orcUi.__main__._require_display") as probe:
        with pytest.raises(SystemExit) as error:
            _main()

    assert error.value.code == 0
    probe.assert_not_called()


@pytest.mark.parametrize(
    "message",
    [
        "couldn't connect to display :1",
        "cannot connect to display :1",
        "can't connect to display :1",
        "no display name and no $DISPLAY environment variable",
    ],
)
def test_display_connection_failure(message: str) -> None:
    with patch(
        "apps.orcUi.display_connection.tk.Tk",
        side_effect=tk.TclError(message),
    ):
        with pytest.raises(DisplayUnavailableError, match="display"):
            create_display_root()


def test_unrelated_tcl_failure_is_not_hidden() -> None:
    with patch(
        "apps.orcUi.display_connection.tk.Tk",
        side_effect=tk.TclError("invalid widget configuration"),
    ):
        with pytest.raises(tk.TclError, match="invalid widget"):
            create_display_root()


def test_successful_root_creation() -> None:
    root = Mock(spec=tk.Tk)

    with patch("apps.orcUi.display_connection.tk.Tk", return_value=root):
        assert create_display_root() is root


def test_display_lost_after_preflight(monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "argv", ["orcUi"])

    with (
        patch("apps.orcUi.__main__._require_display"),
        patch("apps.orcUi.__main__._require_musicforge"),
        patch("apps.orcUi.__main__.splash_requested", return_value=False),
        patch(
            "apps.orcUi.main.main",
            side_effect=DisplayUnavailableError("display disconnected"),
        ),
    ):
        with pytest.raises(SystemExit) as error:
            _main()

    assert error.value.code == 2
    assert error.value.__cause__ is None
    assert "startup cancelled" in capsys.readouterr().err
