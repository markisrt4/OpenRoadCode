# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""! @brief Geometry and outside-tap handling for the navigation Weather popup."""

import tkinter as tk


def weather_panel_label(parent, text, *, foreground, height=0, primary=False):
    """! @brief Create a text row for the weather details panel.
    @param parent Tk widget that owns the new child.
    @param text Text to display.
    @param foreground Foreground color in Tk color syntax.
    @param height Available height in pixels.
    @param primary Primary heading or content supplied to the summary presentation.
    """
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
    """! @brief Keep placement separate from weather state rendering and requests."""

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

    def _set_city_compact(self, compact):
        if compact == self._weather_compact:
            return
        self._weather_compact = compact
        popup = self._popup
        if compact:
            self._popup_body.pack_forget()
            self._city_playback_bar.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
            if popup.grab_current() is popup:
                popup.grab_release()
        else:
            self._city_playback_bar.pack_forget()
            self._popup_body.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
            popup.grab_set()
            popup.focus_set()
        popup.update_idletasks()
        self._position_weather_popup()


def _reposition_radar_popup(panel):
    owner = panel._owner_panel if panel._compact else panel._owner_window
    width = min(
        720 if panel._compact else 600,
        max(280, owner.winfo_width() - 24),
        panel.winfo_screenwidth(),
    )
    panel._data_status.configure(wraplength=max(1, width - 24))
    panel._timestamp.configure(wraplength=max(1, width - 180))
    panel._compact_timestamp.configure(wraplength=max(1, width - 36))
    height = min(panel.winfo_reqheight(), panel.winfo_screenheight())
    x = max(
        0,
        min(
            owner.winfo_rootx() + (owner.winfo_width() - width) // 2,
            panel.winfo_screenwidth() - width,
        ),
    )
    desired_y = (
        owner.winfo_rooty() + owner.winfo_height() - height - 12
        if panel._compact
        else owner.winfo_rooty() + (owner.winfo_height() - height) // 2
    )
    y = max(0, min(desired_y, panel.winfo_screenheight() - height))
    panel.geometry(f"{width}x{height}+{x}+{y}")
