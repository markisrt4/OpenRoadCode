# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Exercise orcUi borderless development-window behavior with real Tk."""

import os
from unittest.mock import Mock, patch

import pytest

from apps.orcUi.display_connection import DisplayUnavailableError
from apps.orcUi.frontend.tk.orc_ui_app import OrcUiApp
from apps.orcUi.frontend.tk.shell_metrics import default_window_geometry


def test_escape_restores_decorations_without_closing_orc() -> None:
    """Keep the application alive when Escape leaves borderless mode."""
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
        (960, 1600, "944x600"),
        (1050, 730, "1034x600"),
        (1280, 720, "1050x600"),
        (1280, 600, "1050x536"),
    ],
)
def test_termux_startup_window_fits_the_display(width: int, height: int, expected: str) -> None:
    assert default_window_geometry("termux", width, height) == expected
