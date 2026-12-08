# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from apps.common.uiTheme.uiTheme import FONT_FAMILY

LIGHTING_PANEL_THEME = {
    "font": FONT_FAMILY,
    "background": "#091321",
    "surface": "#101e30",
    "inset": "#0b1727",
    "border": "#273c54",
    "control": "#1a3048",
    "text": "#edf5ff",
    "muted": "#a4bad0",
    "accent": "#63c3ff",
    "accent_text": "#081725",
    "connected": "#7ee0b3",
    "presets": (
        ("Red", (255, 0, 0)),
        ("Green", (0, 255, 0)),
        ("Blue", (0, 0, 255)),
        ("White", (255, 255, 255)),
        ("Amber", (255, 120, 0)),
        ("Purple", (160, 0, 255)),
    ),
}
