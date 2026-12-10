# SPDX-License-Identifier: MIT
"""! @brief Classify graphical display initialization failures."""

import tkinter as tk


class DisplayUnavailableError(RuntimeError):
    """! @brief The configured graphical display cannot be reached."""


def create_display_root() -> tk.Tk:
    """! @brief Initialize Tk without masking unrelated Tcl failures.
    @return The application Tk root connected to the selected display.
    @exception DisplayUnavailableError Tk cannot connect to the requested display.
    """
    try:
        return tk.Tk()
    except tk.TclError as error:
        message = str(error).lower()
        if (
            "couldn't connect to display" in message
            or "cannot connect to display" in message
            or "can't connect to display" in message
            or "no display name" in message
        ):
            raise DisplayUnavailableError(str(error)) from error
        raise


def destroy_display_root(root: tk.Tk) -> None:
    """! @brief Destroy the root, tolerating an already destroyed Tcl window.
    @param root Tk root that owns the application window.
    """
    try:
        root.destroy()
    except tk.TclError:
        pass
