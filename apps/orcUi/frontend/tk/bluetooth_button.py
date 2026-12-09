# SPDX-License-Identifier: MIT
"""! @brief Top-bar Bluetooth shortcut with a connection-colored icon."""

import tkinter as tk
from collections.abc import Callable

from ui.ui_widget import UiWidget

from .shell_metrics import FONT_STATUS


class BluetoothButton(tk.Button, UiWidget):
    """! @brief Render a Bluetooth settings action in the shell chrome."""

    def __init__(self, parent: tk.Misc, *, background: str, active_background: str) -> None:
        """! @brief Create the Tk control that opens Bluetooth settings when bound.
        @param self Instance of BluetoothButton.
        @param parent Tk widget that owns the new child.
        @param background Background color in Tk color syntax.
        @param active_background Background color used while the Tk button is active.
        """
        super().__init__(
            parent,
            text="BT",
            bg=background,
            activebackground=active_background,
            compound=tk.LEFT,
            relief=tk.FLAT,
            bd=0,
            padx=5,
            pady=5,
            font=("Sans", FONT_STATUS),
            state=tk.DISABLED,
        )
        self._color = ""
        self._icon: tk.PhotoImage | None = None

    def set_action(self, action: Callable[[], None] | None) -> None:
        """! @brief Bind or disable the Bluetooth settings action.
        @param self Instance of BluetoothButton.
        @param action Callback invoked for the associated control action.
        """
        self.configure(
            command=action or "",
            state=tk.NORMAL if action else tk.DISABLED,
            cursor="hand2" if action else "",
        )

    def set_color(self, color: str) -> None:
        """! @brief Regenerate the Bluetooth glyph in the requested color.
        @param self Instance of BluetoothButton.
        @param color Color applied to the widget or icon in Tk color syntax.
        """
        if color == self._color:
            return
        icon = tk.PhotoImage(master=self, width=15, height=19)
        icon.put(color, to=(7, 2, 9, 17))
        for offset in range(5):
            for x, y in (
                (7 + offset, 2 + offset),
                (11 - offset, 6 + offset),
                (7 + offset, 16 - offset),
                (11 - offset, 12 - offset),
                (3 + offset, 6 + offset),
                (3 + offset, 12 - offset),
            ):
                icon.put(color, to=(x, y, x + 2, y + 1))
        self._icon = icon
        self._color = color
        self.configure(image=icon, fg=color, activeforeground=color, disabledforeground=color)
