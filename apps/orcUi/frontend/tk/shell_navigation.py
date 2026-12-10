# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Coordinate screen registration and activation for the Tk shell."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ui.screen_ui_if import ScreenUiIf

if TYPE_CHECKING:
    from .orc_ui_app import OrcUiApp


def add_navigation_destination(app: OrcUiApp, label: str, before: str | None) -> None:
    """! @brief Insert a destination and refresh the shell navigation.
    @param app Owner of the navigation list and sidebar.
    @param label Destination label, stripped and uppercased.
    @param before Existing label before which to insert.
    @exception ValueError If the normalized label is empty.
    """
    nav_label = label.strip().upper()
    if not nav_label:
        raise ValueError("Navigation label must not be empty")
    if nav_label not in app._nav_items:
        if before is not None and before in app._nav_items:
            app._nav_items.insert(app._nav_items.index(before), nav_label)
        else:
            app._nav_items.append(nav_label)
    app._rebuild_side_nav()


def register_shell_screen(
    app: OrcUiApp,
    label: str,
    screen: ScreenUiIf,
    before: str | None,
    show_in_navigation: bool,
    navigation_label: str | None,
) -> None:
    """! @brief Associate a destination with a screen and optionally add a sidebar entry.
    @param app Owner of the screen and sidebar registries.
    @param label Destination label, stripped and uppercased.
    @param screen Registered screen lifecycle interface.
    @param before Existing sidebar label before which to insert.
    @param show_in_navigation Whether to add a sidebar entry.
    @param navigation_label Optional sidebar alias.
    @exception ValueError If the normalized destination is empty.
    """
    nav_label = label.strip().upper()
    if not nav_label:
        raise ValueError("Screen navigation label must not be empty")
    app._screen_registry[nav_label] = screen
    if not hasattr(app, "_screen_navigation_labels"):
        app._screen_navigation_labels = {}
    app._screen_navigation_labels[nav_label] = navigation_label or nav_label
    if show_in_navigation:
        app.register_navigation_destination(navigation_label or nav_label, before=before)


def navigate_shell(app: OrcUiApp, name: str) -> None:
    """! @brief Select a destination, reset chrome, and show its screen or the placeholder.
    @param app Owner of the active screen and chrome.
    @param name Destination label, stripped and uppercased.
    @exception ValueError If the normalized destination is empty.
    """
    nav_name = name.strip().upper()
    if not nav_name:
        raise ValueError("Navigation destination must not be empty")
    if nav_name == "DIAGNOSTICS" and app._active_nav != "DIAGNOSTICS":
        app._diagnostics_return = app._active_nav or "HOME"
    app.set_screen_status("")
    if app._shell is not None:
        app._shell.set_back_action(None)
    app._active_nav = nav_name
    app.navigation_revision += 1
    app._paint_nav()
    screen = app._screen_registry.get(nav_name)
    if screen is not None:
        screen.show()
        return
    app._deactivate_active_screen()
    app._show_placeholder(nav_name)


def set_shell_title(app: OrcUiApp, title: str) -> None:
    """! @brief Update the window title and the breadcrumb for the active destination.
    @param app Owner of the Tk root and navigation labels.
    @param title New screen title, or empty to clear the screen title.
    """
    title = title.strip()
    base = getattr(app, "_application_name", "OpenRoadCode")
    app._root.title(base if not title else f"{base} | {title}")
    if app._shell is not None:
        leaf = title.upper()
        labels = getattr(app, "_screen_navigation_labels", {})
        current = labels.get(app._active_nav, app._active_nav)
        parts = (current, leaf) if leaf and leaf != app._active_nav else (current,)
        app._shell.set_breadcrumb(*parts)


def activate_shell_screen(app: OrcUiApp, screen: ScreenUiIf) -> None:
    """! @brief Hide the previous screen and clear its back action before activating a new screen.
    @param app Owner of the active screen and chrome.
    @param screen Screen to activate. Re-selecting it has no effect.
    """
    previous = app._active_screen
    if previous is screen:
        return
    if previous is not None:
        previous.hide()
    if app._shell is not None:
        app._shell.set_back_action(None)
    app._active_screen = screen


def deactivate_shell_screen(app: OrcUiApp) -> None:
    """! @brief Clear the current screen and reset transient title, back action, and status.
    @param app Owner of the active screen and chrome.
    """
    active_screen = app._active_screen
    app._active_screen = None
    if active_screen is not None:
        active_screen.hide()
    if app._shell is not None:
        app._shell.set_back_action(None)
        app._shell.set_status("")
    app._root.title(getattr(app, "_application_name", "OpenRoadCode"))
