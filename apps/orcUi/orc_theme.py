# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Small orcUi theme-mode presentation helpers."""

from ui.theme import ThemeMode


def toggle(mode: ThemeMode) -> ThemeMode:
    """! @brief Select the opposite light or dark theme.
    @param mode Selected presentation or operating mode.
    @return The opposite light or dark theme mode.
    """
    return ThemeMode.LIGHT if mode is ThemeMode.DARK else ThemeMode.DARK


def toggle_label(mode: ThemeMode) -> str:
    """! @brief Choose the label describing the theme toggle action.
    @param mode Selected presentation or operating mode.
    @return Action label naming the theme selected by the toggle.
    """
    return "☀  LIGHT" if mode is ThemeMode.DARK else "☾  DARK"
