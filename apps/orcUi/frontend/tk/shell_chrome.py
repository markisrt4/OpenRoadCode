# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Reusable chrome builders for the integrated orcUi window."""

from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Callable

from ui.theme import ThemeBundle

from .bluetooth_button import BluetoothButton
from .connectivity_button import ConnectivityButton
from .shell_metrics import (
    FONT_BRAND,
    FONT_CLOCK,
    FONT_POWER,
    FONT_SMALL,
    FONT_STATUS,
    FOOTER_HEIGHT,
    SHELL_PAD_X,
    TOP_BAR_HEIGHT,
)


def build_top_bar(
    root: tk.Misc,
    *,
    theme: ThemeBundle,
    on_power: Callable[[], None],
    on_online_toggle: Callable[[], None] = lambda: None,
) -> tuple[tk.Label, tk.Label, tk.Label, BluetoothButton, ConnectivityButton]:
    """! @brief Build and grid the branded top bar with status and power controls.
    @param root Tk parent for the top bar.
    @param theme Top-bar palette and control styles.
    @param on_power Callback invoked to open the power dialog.
    @param on_online_toggle Callback invoked to request a change in online mode.
    @return Clock, weather, and position labels followed by Bluetooth and connectivity controls.
    """
    ui = theme.ui
    bar = tk.Frame(root, bg=ui.surface_alt, height=TOP_BAR_HEIGHT)
    bar.grid(row=0, column=0, columnspan=2, sticky="ew")
    bar.grid_propagate(False)
    bar.grid_columnconfigure(1, weight=1)

    brand = tk.Frame(bar, bg=ui.surface_alt)
    brand.grid(row=0, column=0, sticky="w", padx=(10, 8))
    _build_logo_mark(brand, theme)
    for letter, color in (
        ("O", ui.accent_primary),
        ("R", ui.accent_danger),
        ("C", ui.accent_success),
    ):
        tk.Label(
            brand,
            text=letter,
            fg=color,
            bg=ui.surface_alt,
            font=("Sans", FONT_BRAND, "bold"),
            padx=0,
            pady=0,
            bd=0,
        ).pack(side=tk.LEFT)
    tk.Label(
        brand,
        text="ui",
        fg=ui.text_muted,
        bg=ui.surface_alt,
        font=("Monospace", FONT_STATUS),
        padx=0,
    ).pack(side=tk.LEFT, padx=(3, 0), pady=(5, 0))

    clock = tk.Label(
        bar,
        fg=ui.text,
        bg=ui.surface_alt,
        font=("Sans", FONT_CLOCK, "bold"),
    )
    clock.grid(row=0, column=1)

    status = tk.Frame(bar, bg=ui.surface_alt)
    status.grid(row=0, column=2, padx=(8, 14), sticky="e")
    weather = tk.Label(
        status,
        text="☁  --°",
        fg=ui.text,
        bg=ui.surface_alt,
        font=("Sans", FONT_STATUS, "bold"),
    )
    weather.pack(side=tk.LEFT, padx=(0, 10))
    position = tk.Label(
        status,
        text="GPS --   ◌",
        fg=ui.text_muted,
        bg=ui.surface_alt,
        font=("Sans", FONT_STATUS),
    )
    position.pack(side=tk.LEFT, padx=(0, 6))
    bluetooth = BluetoothButton(
        status, background=ui.surface_alt, active_background=ui.control_active
    )
    bluetooth.pack(side=tk.LEFT, padx=(0, 10))
    online = ConnectivityButton(
        status,
        command=on_online_toggle,
        background=ui.control_background,
        active_background=ui.control_active,
        muted=ui.text_muted,
    )
    online.pack(side=tk.LEFT, padx=(0, 8))
    tk.Button(
        status,
        text="⏻",
        command=on_power,
        bg=ui.control_background,
        fg=ui.control_text,
        activebackground=ui.control_active,
        activeforeground=ui.accent_danger,
        relief=tk.FLAT,
        bd=0,
        highlightthickness=0,
        width=3,
        font=("Sans", FONT_POWER, "bold"),
        cursor="hand2",
    ).pack(side=tk.LEFT)
    return clock, weather, position, bluetooth, online


def build_footer(root: tk.Misc, *, theme: ThemeBundle) -> tuple[tk.Label, tk.Label]:
    """! @brief Build and grid the persistent breadcrumb and service-status footer.
    @param root Tk parent for the footer.
    @param theme Footer palette and label styles.
    @return Breadcrumb and status labels that the shell updates after construction.
    """
    ui = theme.ui
    footer = tk.Frame(root, bg=ui.surface_alt, height=FOOTER_HEIGHT)
    footer.grid(row=3, column=0, columnspan=2, sticky="ew")
    footer.grid_propagate(False)
    footer.grid_columnconfigure(1, weight=1)
    breadcrumb = tk.Label(
        footer,
        text="HOME",
        fg=ui.text_muted,
        bg=ui.surface_alt,
        font=("Sans", FONT_SMALL, "bold"),
    )
    breadcrumb.grid(row=0, column=0, sticky="w", padx=(10, 8), pady=2)
    status = tk.Label(
        footer,
        text="GPS --   |   ADS-B --   |   RF --   |   OBD --",
        fg=ui.text_muted,
        bg=ui.surface_alt,
        font=("Sans", FONT_SMALL),
    )
    status.grid(row=0, column=1, pady=2)
    return breadcrumb, status


def _build_logo_mark(parent: tk.Misc, theme: ThemeBundle) -> None:
    ui = theme.ui
    logo = tk.Canvas(
        parent,
        width=32,
        height=30,
        bg=ui.surface_alt,
        highlightthickness=0,
        bd=0,
    )
    logo.pack(side=tk.LEFT, padx=(0, 4))
    logo.create_line(16, 3, 3, 26, fill=ui.accent_primary, width=4)
    logo.create_line(3, 26, 29, 26, fill=ui.accent_danger, width=4)
    logo.create_line(29, 26, 16, 3, fill=ui.accent_success, width=4)
    logo.create_line(16, 9, 16, 21, fill=ui.text_muted, width=2, dash=(3, 3))


def build_settings_button(
    root: tk.Misc, *, current_theme: Callable[[], ThemeBundle], on_settings: Callable[[], None]
) -> tk.Canvas:
    """! @brief Build the focusable settings gear and bind pointer and keyboard activation.
    @param root Shell window that owns the control.
    @param current_theme Supplies the palette used during construction and hover events.
    @param on_settings Callback invoked when the user activates the gear.
    @return Canvas containing the updated gear.
    """
    ui = current_theme().ui
    settings_space = tk.Frame(root, bg=ui.background)
    settings_space.place(relx=1.0, rely=1.0, x=-SHELL_PAD_X, anchor="se", width=78, height=74)
    button = tk.Canvas(
        settings_space,
        bg=ui.background,
        bd=0,
        highlightthickness=0,
        cursor="hand2",
        takefocus=True,
    )
    button.place(
        relx=0.5,
        rely=0.5,
        anchor="center",
        width=64,
        height=64,
    )
    # Draw the gear around its geometric center; font glyphs carry uneven
    # baseline padding even when their button is centered.
    points: list[float] = []
    for tooth in range(12):
        for fraction, radius in ((0.0, 15), (0.2, 19), (0.6, 19), (0.8, 15)):
            angle = (tooth + fraction) * math.tau / 12
            points.extend((32 + radius * math.cos(angle), 32 + radius * math.sin(angle)))
    button.create_polygon(
        *points,
        fill=ui.text_muted,
        outline="",
        tags="gear",
    )
    button.create_oval(
        23,
        23,
        41,
        41,
        fill=ui.background,
        outline="",
    )
    button.bind(
        "<Enter>",
        lambda _event: button.itemconfigure("gear", fill=current_theme().ui.accent_primary),
    )
    button.bind(
        "<Leave>",
        lambda _event: button.itemconfigure("gear", fill=current_theme().ui.text_muted),
    )
    button.bind("<Button-1>", lambda _event: on_settings())
    button.bind("<Return>", lambda _event: on_settings())
    button.bind("<space>", lambda _event: on_settings())
    settings_space.lift()
    tk.Misc.lift(button)
    return button
