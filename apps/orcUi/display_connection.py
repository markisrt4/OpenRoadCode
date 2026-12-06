# SPDX-License-Identifier: MIT
"""Classify graphical display initialization failures."""

import tkinter as tk


class DisplayUnavailableError(RuntimeError):
    """The configured graphical display cannot be reached."""


def create_display_root() -> tk.Tk:
    """Initialize Tk without masking unrelated Tcl failures."""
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
