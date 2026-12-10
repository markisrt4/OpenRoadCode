# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Exercise orcUi borderless development-window behavior with real Tk."""

import os
from unittest.mock import Mock, patch

import pytest

from apps.orcUi.display_connection import DisplayUnavailableError
from apps.orcUi.frontend.tk.orc_ui_app import OrcUiApp
from apps.orcUi.frontend.tk.shell_construction import configure_window
from apps.orcUi.frontend.tk.shell_metrics import default_window_geometry


def test_escape_restores_decorations_without_closing_orc() -> None:
    """! @brief Keep the application alive when Escape leaves borderless mode."""
    environment = {
        "OPENROAD_INSTALL_TARGET": "linux-dev",
        "ORCUI_FULLSCREEN": "0",
        "ORCUI_BORDERLESS": "1",
        "ORCUI_GEOMETRY": "1280x720",
    }
    with patch.dict(os.environ, environment, clear=False):
        try:
            app = OrcUiApp(lifecycle_handler=Mock())
        except DisplayUnavailableError as error:
            pytest.skip(f"Tk display unavailable: {error}")
    try:
        assert app._borderless
        assert bool(app._root.overrideredirect())

        app._root.update()
        app._root.focus_force()
        app._root.event_generate("<Escape>")
        app._root.update()

        assert not app._borderless
        assert not bool(app._root.overrideredirect())
        assert app._root.winfo_exists()
    finally:
        app._root.destroy()



@pytest.mark.parametrize(
    ("width", "height", "expected"),
    [
        (1080, 2017, "1050x720"),
        (960, 1600, "944x720"),
        (1050, 730, "1034x666"),
        (800, 1600, "784x720"),
        (1280, 720, "1050x656"),
        (1280, 600, "1050x536"),
    ],
)
def test_termux_startup_window_fits_the_display(width: int, height: int, expected: str) -> None:
    assert default_window_geometry("termux", width, height) == expected


def test_termux_refits_after_the_x11_display_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ORCUI_GEOMETRY", raising=False)
    root = Mock()
    root.winfo_screenwidth.side_effect = [1280, 860]
    root.winfo_screenheight.side_effect = [720, 1600]
    root.winfo_width.return_value = 1050
    root.winfo_height.return_value = 656
    root.winfo_rootx.return_value = 50
    root.winfo_rooty.return_value = 30

    configure_window(root, "termux", False, False, Mock())
    root.geometry.assert_called_once_with("1050x656")
    _, refit, window = root.after.call_args.args
    refit(window)
    root.geometry.assert_called_with("844x656+0+0")
