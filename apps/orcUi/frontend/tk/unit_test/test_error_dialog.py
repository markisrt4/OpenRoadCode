# SPDX-License-Identifier: MIT
"""! @brief Error dialog lifecycle tests without requiring an X display."""

from unittest.mock import MagicMock, patch

from apps.orcUi.frontend.tk.error_dialog import ErrorDialog


def test_dismiss_is_safe_without_window():
    """! @brief Verify that dismiss is safe without window."""
    dialog = ErrorDialog(MagicMock(), lambda: MagicMock())
    dialog.dismiss()
    assert dialog._window is None


def test_dismiss_closes_window_once():
    """! @brief Verify that dismiss closes window once."""
    dialog = ErrorDialog(MagicMock(), lambda: MagicMock())
    window = MagicMock()
    window.winfo_exists.return_value = True
    dialog._window = window
    dialog.dismiss()
    window.destroy.assert_called_once_with()
    assert dialog._window is None
    dialog.dismiss()
    window.destroy.assert_called_once_with()


def test_show_replaces_existing_dialog():
    """! @brief Verify that show replaces existing dialog."""
    root = MagicMock()
    root.winfo_screenheight.return_value = 720
    theme = MagicMock()
    dialog = ErrorDialog(root, lambda: theme)
    old = MagicMock()
    old.winfo_exists.return_value = True
    dialog._window = old
    with (
        patch("apps.orcUi.frontend.tk.error_dialog.tk.Toplevel") as top,
        patch("apps.orcUi.frontend.tk.error_dialog.tk.Label"),
        patch("apps.orcUi.frontend.tk.error_dialog.tk.Button"),
    ):
        dialog.show("ADS-B Map Unavailable", "Connection refused")
    old.destroy.assert_called_once_with()
    top.assert_called_once_with(root)
    assert dialog._window is top.return_value
    top.return_value.title.assert_called_once_with("ADS-B Map Unavailable")
