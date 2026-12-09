# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""! @brief Provider buttons for the Trending radio panel."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .trending_radio_panel import TrendingRadioPanel


def _build_provider_button(
    panel: TrendingRadioPanel,
    parent: tk.Misc,
    provider: str,
    accent: str,
    command: Callable[[], None],
    *,
    column: int,
) -> tuple[tk.Button, tk.Canvas]:
    ui = panel._theme.ui
    frame = tk.Frame(
        parent, bg=ui.control_background, highlightthickness=1, highlightbackground=ui.border
    )
    frame.grid(row=0, column=column, sticky="ew", padx=3)
    logo = tk.Canvas(
        frame, width=30, height=30, bg=ui.control_background, bd=0, highlightthickness=0
    )
    logo.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 1))
    button = panel._button(
        frame, provider.upper(), lambda: panel._invoke_provider(provider, command)
    )
    button.configure(fg=accent, disabledforeground=ui.text_muted, pady=10)
    button.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    logo.bind("<Button-1>", lambda _event: button.invoke())
    frame.bind("<Button-1>", lambda _event: button.invoke())
    return button, logo


def _ignore_error(_provider: str, _message: str) -> None:
    """Discard media errors when the caller supplies no error handler."""


def _invoke_media_action(
    panel: TrendingRadioPanel, provider: str, command: Callable[[], None]
) -> None:
    try:
        command()
    except (OSError, RuntimeError, ValueError, tk.TclError) as error:
        name = "YouTube" if provider == "youtube" else "Spotify"
        panel._on_media_error(name, str(error))
