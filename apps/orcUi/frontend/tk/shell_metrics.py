# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Reference layout metrics for the integrated 1280x720 orcUi shell."""

TARGET_WIDTH = 1280
TARGET_HEIGHT = 720
TARGET_GEOMETRY = f"{TARGET_WIDTH}x{TARGET_HEIGHT}"

TOP_BAR_HEIGHT = 48
BOTTOM_BAR_HEIGHT = 44
FOOTER_HEIGHT = 30
SIDE_NAV_WIDTH = 120
CONTEXT_RAIL_WIDTH = 340

SHELL_PAD_X = 10
SHELL_PAD_Y = 8
CONTROL_PAD_X = 6

FONT_TINY = 10
FONT_SMALL = 11
FONT_CONTROL = 12
FONT_BODY = 13
FONT_STATUS = 14
FONT_CLOCK = 20
FONT_BRAND = 24
FONT_POWER = 19


def default_window_geometry(target: str | None, screen_width: int, screen_height: int) -> str:
    """Size the startup window using the display's logical pixel dimensions."""
    if target == "termux":
        # Reserve room for X11 window borders, the title bar and desktop panels.
        preferred_width = 840 if screen_height > screen_width else 1050
        width = max(1, min(preferred_width, screen_width - 16))
        height = max(1, min(600, screen_height - 64))
    else:
        width = min(TARGET_WIDTH, screen_width)
        height = min(TARGET_HEIGHT, screen_height)
    return f"{width}x{height}"
