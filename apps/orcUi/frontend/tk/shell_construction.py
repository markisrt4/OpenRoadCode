# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Construct shell widgets independently of the application's lifecycle owner."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from typing import TYPE_CHECKING

from ui.theme import ThemeBundle, ThemeMode

from .shell_metrics import default_window_geometry
from .shell_view import OrcUiShellView

if TYPE_CHECKING:
    from .orc_ui_app import OrcUiApp


def build_shell(app: OrcUiApp, factory: type[OrcUiShellView]) -> None:
    """! @brief Mount the shell view and synchronize its initial connectivity.
    @param app Application supplying chrome callbacks and screen ownership.
    @param factory Type used to construct the shell view.
    @exception RuntimeError If the power dialog has not been initialized.
    """
    if app._power_dialog is None:
        raise RuntimeError("Power dialog must be initialized before shell construction")
    app._shell = factory(
        app._root,
        theme=app._theme,
        theme_mode=app._theme_mode,
        nav_items=app._nav_items,
        active_nav=app._active_nav,
        on_navigate=app._navigate_from_sidebar,
        on_power=app._power_dialog.show,
        on_online_toggle=app._toggle_online_mode,
        on_theme_toggle=app._toggle_theme,
        on_settings=app._open_settings,
        on_volume_down=app._request_volume_down,
        on_volume_up=app._request_volume_up,
        volume_text=app._volume_text(),
    )
    app._content = app._shell.content
    if app.online_mode is not None:
        app.set_online_status(app.online_mode.online, app._internet_status)


def format_volume(percent: float | None, muted: bool | None) -> str:
    """! @brief Format the shell's retained volume readout.
    @param percent Volume as a percentage or None when unknown.
    @param muted Current mute state, if known.
    @return Speaker icon followed by a rounded percentage or placeholder.
    """
    icon = "🔇" if muted else "🔊"
    return f"{icon} --" if percent is None else f"{icon} {round(percent)}%"


def toggle_shell_theme(
    app: OrcUiApp,
    mode_toggle: Callable[[ThemeMode], ThemeMode],
    bundle: Callable[[ThemeMode], ThemeBundle],
) -> None:
    """! @brief Rebuild chrome and coordinate a theme transition for the active screen.
    @param app Application owning the current mode, theme, and screen.
    @param mode_toggle Function mapping the current mode to the next mode.
    @param bundle Function resolving presentation colors and styles for a mode.
    """
    app._theme_mode = mode_toggle(app._theme_mode)
    app._theme = bundle(app._theme_mode)
    active_screen = app._active_screen
    set_theme_mode = getattr(active_screen, "set_theme_mode", None)
    if active_screen is not None and not callable(set_theme_mode):
        # Stop embedded renderers before their native host widgets are destroyed.
        app._deactivate_active_screen()
    theme_change_handler = app._theme_change_handler
    if theme_change_handler is not None:
        theme_change_handler(app._theme_mode)
    if app._power_dialog is not None:
        app._power_dialog.close()
    app._rebuild_shell_theme()
    if callable(set_theme_mode):
        set_theme_mode(app._theme_mode)
    elif active_screen is not None:
        app.navigate_to(app._active_nav)


def leave_native_waze(app: OrcUiApp) -> None:
    """Return to the map only when the Waze screen is still foregrounded."""
    if app._active_nav in {"WAZE", "WAZE_NATIVE"}:
        app.navigate_to("NAVIGATION")


def configure_window(
    root: tk.Tk,
    target: str | None,
    fullscreen: bool,
    borderless: bool,
    restore_decorations: Callable[[object], None],
) -> None:
    """Set startup geometry and account for Termux:X11's late display resize."""
    if fullscreen:
        root.attributes("-fullscreen", True)
        return

    screen_width, screen_height = root.winfo_screenwidth(), root.winfo_screenheight()
    override = os.environ.get("ORCUI_GEOMETRY")
    root.geometry(
        default_window_geometry(target, screen_width, screen_height)
        if override is None
        else override
    )
    root.resizable(True, True)
    if target != "termux":
        root.minsize(min(800, screen_width), min(480, screen_height))
    elif override is None:
        root.after(750, _fit_termux_startup_window, root)
    if borderless:
        root.overrideredirect(True)
        root.bind("<Escape>", restore_decorations)


def _fit_termux_startup_window(root: tk.Tk) -> None:
    screen_width, screen_height = root.winfo_screenwidth(), root.winfo_screenheight()
    geometry = default_window_geometry("termux", screen_width, screen_height)
    width, height = map(int, geometry.split("x"))
    current_width, current_height = root.winfo_width(), root.winfo_height()
    width, height = min(width, current_width), min(height, current_height)
    if root.winfo_rootx() + width > screen_width or root.winfo_rooty() + height > screen_height:
        root.geometry(f"{width}x{height}+0+0")
    elif (width, height) != (current_width, current_height):
        root.geometry(f"{width}x{height}")
