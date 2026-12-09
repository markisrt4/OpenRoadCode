# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Online-mode button with Android-style ascending signal bars."""

import tkinter as tk

from ui.ui_widget import UiWidget


class ConnectivityButton(tk.Button, UiWidget):
    """! @brief Render connectivity and online policy state in the shell chrome."""

    def __init__(self, parent, *, command, background, active_background, muted):
        """! @brief Create the connection indicator and bind its online-mode action.
        @param self Instance of ConnectivityButton.
        @param parent Tk widget that owns the new child.
        @param command Callback invoked when the control is activated.
        @param background Background color in Tk color syntax.
        @param active_background Background color used while the Tk button is active.
        @param muted Mute state, or None when unavailable.
        """
        self._muted = muted
        self._last_status = None
        super().__init__(
            parent,
            command=command,
            bg=background,
            activebackground=active_background,
            relief=tk.FLAT,
            bd=0,
            highlightthickness=0,
            font=("Sans", 10, "bold"),
            cursor="hand2",
            compound=tk.RIGHT,
            padx=8,
            pady=5,
        )
        self.set_status("ONLINE · CHECKING", muted, False)

    def set_status(self, text: str, color: str, connected: bool) -> None:
        """! @brief Repaint the indicator only if its label, color, or connection state changes.
        @param self Instance of ConnectivityButton.
        @param text Text to display.
        @param color Color applied to the widget or icon in Tk color syntax.
        @param connected Whether the connection is currently active.
        """
        status = (text, color, connected)
        if status == self._last_status:
            return
        self._last_status = status
        image = tk.PhotoImage(master=self, width=32, height=22)
        for index, height in enumerate((5, 9, 13, 17)):
            left = 3 + index * 7
            image.put(color if connected else self._muted, to=(left, 20 - height, left + 5, 20))
        self._bars_image = image
        self.configure(text=text + " ", fg=color, image=image)
