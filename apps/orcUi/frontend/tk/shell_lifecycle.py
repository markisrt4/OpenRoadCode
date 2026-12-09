# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Tk shell window setup, event loop, and owned-resource teardown."""

from __future__ import annotations

import os
import signal
from collections.abc import Callable
from typing import TYPE_CHECKING

from common.host_config import installed_target, orcui_borderless_default, orcui_fullscreen_default
from common.resource_cleanup import ResourceCleanup, close_resources

from .shell_metrics import TARGET_GEOMETRY, TARGET_HEIGHT, TARGET_WIDTH

if TYPE_CHECKING:
    from .orc_ui_app import OrcUiApp


def configure_window(app: OrcUiApp) -> None:
    """! @brief Apply fullscreen, borderless, or windowed layout for the host platform.
    @param app Application that owns the Tk root and window state.
    """
    target = installed_target()
    fullscreen = orcui_fullscreen_default()
    app._borderless = orcui_borderless_default() and not fullscreen
    screen_width = app._root.winfo_screenwidth()
    screen_height = app._root.winfo_screenheight()
    default_geometry = "1024x600" if target == "termux" else TARGET_GEOMETRY
    if target != "termux":
        default_geometry = (
            f"{min(TARGET_WIDTH, screen_width)}x{min(TARGET_HEIGHT, screen_height)}"
        )
    geometry = os.environ.get("ORCUI_GEOMETRY", default_geometry)
    if fullscreen:
        app._root.attributes("-fullscreen", True)
    else:
        app._root.geometry(geometry)
        app._root.resizable(True, True)
        if target != "termux":
            app._root.minsize(min(800, screen_width), min(480, screen_height))
        if app._borderless:
            app._root.overrideredirect(True)
            app._root.bind("<Escape>", app._restore_window_decorations)


def restore_window_decorations(app: OrcUiApp) -> None:
    """! @brief Restore the window manager decorations when borderless mode is active.
    @param app Application that owns the Tk root and borderless state.
    """
    if not app._borderless:
        return
    app._borderless = False
    app._root.overrideredirect(False)
    app._root.resizable(True, True)
    app._root.minsize(TARGET_WIDTH, TARGET_HEIGHT)


def run_shell(app: OrcUiApp, on_ui_ready: Callable[[], None] | None) -> None:
    """! @brief Run the Tk loop and restore signal handling on exit.
    @param app Application that owns the root and initial destination.
    @param on_ui_ready Optional callback scheduled after startup navigation.
    @exception RuntimeError If the initial destination is unset.
    """
    old_signal_handler = signal.getsignal(signal.SIGINT)

    def restore_signal_handler() -> None:
        signal.signal(signal.SIGINT, old_signal_handler)

    with ResourceCleanup() as cleanup:
        cleanup.callback(app.shutdown)
        cleanup.callback(restore_signal_handler)
        try:
            app._root.protocol("WM_DELETE_WINDOW", app._on_close)
            signal.signal(signal.SIGINT, app._on_sigint)
            if app._initial_destination is None:
                raise RuntimeError("Initial navigation destination is not configured")
            app.navigate_to(app._initial_destination)
            if on_ui_ready is not None:
                app._root.after_idle(on_ui_ready)
            app._root.mainloop()
        except KeyboardInterrupt:
            pass


def shutdown_shell(app: OrcUiApp) -> None:
    """! @brief Close the callback queue and attempt all owned frontend cleanup once.
    @param app Application that owns the callbacks, widgets, and root.
    """
    if app._closing:
        return
    app._closing = True
    app._callback_queue.close()
    active_screen, app._active_screen = app._active_screen, None
    callbacks = tuple(app._ui_callbacks)
    close_resources(
        *(lambda token=token: app.cancel_ui_callback(token) for token in callbacks),
        *([active_screen.hide] if active_screen is not None else []),
        *([app._power_dialog.close] if app._power_dialog is not None else []),
        *([app._shell.close] if app._shell is not None else []),
        app._performance_overlay.close,
        app._destroy_root,
    )
