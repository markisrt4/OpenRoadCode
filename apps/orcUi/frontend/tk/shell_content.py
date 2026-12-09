# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Small content helpers for the integrated orcUi shell."""

from __future__ import annotations

import tkinter as tk

from ui.theme import ThemeBundle

from .shell_metrics import FONT_BODY, FONT_CONTROL, FONT_SMALL


def panel(
    parent: tk.Misc,
    title: str,
    accent: str,
    *,
    theme: ThemeBundle,
    icon: str = "",
    compact: bool = False,
) -> tk.Frame:
    """! @brief Create a themed shell content card for the named destination.
    @param parent Tk widget that owns the new child.
    @param title Title displayed to the user.
    @param accent Accent color in Tk color syntax.
    @param theme Current UI theme used for rendering.
    @param icon Image or semantic icon to present in the control.
    @param compact Whether to build the compact presentation layout.
    @return Tk content frame containing the styled destination header.
    """
    ui = theme.ui
    frame = tk.Frame(
        parent,
        bg=ui.surface,
        highlightthickness=1,
        highlightcolor=ui.border,
        highlightbackground=ui.border,
    )
    tk.Label(
        frame,
        text=f"{icon}  {title}" if icon else title,
        fg=accent,
        bg=ui.surface,
        font=("Sans", FONT_CONTROL if compact else FONT_CONTROL + 1, "bold"),
    ).pack(anchor="nw", padx=14, pady=(5, 2) if compact else (11, 4))
    return frame


def add_summary(
    parent: tk.Misc,
    primary: str,
    secondary: str,
    *,
    theme: ThemeBundle,
) -> None:
    """! @brief Add primary and secondary summary text to a shell content card.
    @param parent Tk widget that owns the new child.
    @param primary Primary heading or content supplied to the summary presentation.
    @param secondary Supporting summary text for the shell content card.
    @param theme Current UI theme used for rendering.
    """
    ui = theme.ui
    tk.Label(
        parent,
        text=primary,
        fg=ui.text,
        bg=ui.surface,
        font=("Sans", FONT_BODY + 3, "bold"),
    ).pack(anchor="w", padx=16, pady=(12, 2))
    tk.Label(
        parent,
        text=secondary,
        fg=ui.text_muted,
        bg=ui.surface,
        font=("Sans", FONT_SMALL + 1),
    ).pack(anchor="w", padx=16)
