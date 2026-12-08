# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""Geometry and outside-tap handling for the navigation Weather popup."""

import tkinter as tk


def weather_panel_label(parent, text, *, foreground, height=0, primary=False):
    item = tk.Label(
        parent,
        text=text,
        bg=parent.cget("bg"),
        fg=foreground,
        font=("Sans", 13, "bold") if primary else ("Sans", 11),
        anchor="w",
        justify=tk.LEFT,
        wraplength=580,
        height=height,
    )
    item.pack(fill=tk.X, pady=3)
    return item


class WeatherPopupPositioning:
    """Keep placement separate from weather state rendering and requests."""

    def _position_weather_popup(self):
        popup = self._popup
        owner = self._panel if self._weather_compact else self._panel.winfo_toplevel()
        width = min(
            720 if self._weather_compact else 660,
            max(280, owner.winfo_width() - 24),
            popup.winfo_screenwidth() - 12,
        )
        height = min(popup.winfo_reqheight(), popup.winfo_screenheight() - 24)
        x = max(
            0,
            min(
                owner.winfo_rootx() + (owner.winfo_width() - width) // 2,
                popup.winfo_screenwidth() - width,
            ),
        )
        desired_y = (
            owner.winfo_rooty() + owner.winfo_height() - height - 12
            if self._weather_compact
            else owner.winfo_rooty() + (owner.winfo_height() - height) // 2
        )
        y = max(0, min(desired_y, popup.winfo_screenheight() - height))
        popup.geometry(f"{width}x{height}+{x}+{y}")

    def _outside_popup_press(self, event):
        popup = self._popup
        if popup is not None and not (
            popup.winfo_rootx() <= event.x_root < popup.winfo_rootx() + popup.winfo_width()
            and popup.winfo_rooty() <= event.y_root < popup.winfo_rooty() + popup.winfo_height()
        ):
            self._close_popup()
            return "break"
