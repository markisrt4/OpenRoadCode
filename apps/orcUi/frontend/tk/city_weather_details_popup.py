# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief City weather details render contract state without provider or map access."""

import tkinter as tk
from tkinter import ttk

from frontends.common.weather_overlay_format import city_time_label, weather_value
from frontends.tk.navigation_rail_surface import draw_rail_backdrop, navigation_rail_theme
from frontends.tk.touch_button import TouchButton
from ui.ui_widget import UiWidget


class CityWeatherDetailsPopup(tk.Toplevel, UiWidget):
    """! @brief Show a selected city's model estimates and cached hourly values."""

    def __init__(self, owner, state, *, ui, imperial, on_close):
        """! @brief Build and position a transient details view owned by the weather panel.
        @param self Instance of CityWeatherDetailsPopup.
        @param owner Owning widget for the transient popup.
        @param state Latest presentation state for the associated weather layer.
        @param ui Current Tk presentation colors.
        @param imperial Whether display measurements use imperial units.
        @param on_close Callback invoked to close the surface.
        """
        super().__init__(owner, bg=ui.control_background)
        self._closed = False
        self._on_close = on_close
        self.withdraw()
        ui = navigation_rail_theme(self, ui)
        draw_rail_backdrop(self, lambda: ui)
        self.overrideredirect(True)
        self.transient(owner.winfo_toplevel())
        self._owner, self._imperial = owner, imperial
        body = tk.Frame(self, bg=ui.surface, padx=12, pady=8)
        body.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        header = tk.Frame(body, bg=ui.surface)
        header.pack(fill=tk.X)
        self._title = tk.Label(header, bg=ui.surface, fg=ui.text, font=("Sans", 18, "bold"))
        self._title.pack(side=tk.LEFT)
        TouchButton(header, "Close  ×", on_close, ui, width=110).pack(side=tk.RIGHT)
        self._time = tk.Label(
            body,
            bg=ui.control_background,
            fg=ui.text_muted,
            font=("Sans", 11),
            anchor="w",
            justify=tk.LEFT,
            wraplength=580,
        )
        self._time.pack(fill=tk.X, pady=3)
        self._summary = tk.Label(
            body,
            bg=ui.control_background,
            fg=ui.text,
            font=("Sans", 14, "bold"),
            anchor="w",
            justify=tk.LEFT,
            wraplength=580,
            padx=8,
            pady=6,
            highlightthickness=1,
            highlightbackground=ui.border,
        )
        self._summary.pack(fill=tk.X, pady=4)
        self._source = tk.Label(
            body,
            bg=ui.control_background,
            fg=ui.text_muted,
            font=("Sans", 11),
            anchor="w",
            justify=tk.LEFT,
            wraplength=580,
        )
        self._source.pack(fill=tk.X, pady=3)
        table_host = tk.Frame(body, bg=ui.control_background)
        table_host.pack(fill=tk.BOTH, expand=True)
        style = ttk.Style(self)
        style.configure(
            "CityWeather.Treeview",
            background=ui.control_background,
            fieldbackground=ui.control_background,
            foreground=ui.text,
            rowheight=40,
            font=("Sans", 12),
            borderwidth=0,
            relief=tk.FLAT,
            bordercolor=ui.border,
            lightcolor=ui.border,
            darkcolor=ui.border,
        )
        style.layout("CityWeather.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.map(
            "CityWeather.Treeview",
            background=[("selected", ui.control_active)],
            foreground=[("selected", ui.text)],
        )
        style.configure(
            "CityWeather.Treeview.Heading",
            background=ui.control_background,
            foreground=ui.text,
            font=("Sans", 11, "bold"),
            relief=tk.FLAT,
            borderwidth=0,
            bordercolor=ui.border,
            lightcolor=ui.border,
            darkcolor=ui.border,
        )
        style.map(
            "CityWeather.Treeview.Heading",
            background=[("active", ui.border)],
            foreground=[("active", ui.text)],
        )
        self._table = ttk.Treeview(
            table_host,
            style="CityWeather.Treeview",
            columns=("time", "temp", "wind", "rain"),
            show="headings",
            height=5,
        )
        for name, label, width in (
            ("time", "Local time", 190),
            ("temp", "Temp", 100),
            ("wind", "Wind", 120),
            ("rain", "Rain / hour", 120),
        ):
            self._table.heading(name, text=label)
            self._table.column(name, width=width, minwidth=55, anchor="w")
        self._table.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        arrows = tk.Frame(table_host, bg=ui.control_background)
        arrows.pack(side=tk.RIGHT, fill=tk.Y, padx=(6, 0))
        for text, delta in (("▲", -4), ("▼", 4)):
            TouchButton(
                arrows,
                text,
                lambda amount=delta: self._table.yview_scroll(amount, "units"),
                ui,
                width=56,
            ).pack()
        self.bind("<Escape>", lambda _event: on_close())
        self.bind("<Button-1>", self._outside_press, add="+")
        self.render(state)
        self.update_idletasks()
        root = owner.winfo_toplevel()
        width = min(660, max(280, root.winfo_width() - 24))
        height = min(self.winfo_reqheight(), max(200, root.winfo_height() - 24))
        x = max(0, root.winfo_rootx() + (root.winfo_width() - width) // 2)
        y = max(0, root.winfo_rooty() + (root.winfo_height() - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.deiconify()
        self.lift()
        self.grab_set()
        self.focus_set()

    def _outside_press(self, event):
        if not (
            self.winfo_rootx() <= event.x_root < self.winfo_rootx() + self.winfo_width()
            and self.winfo_rooty() <= event.y_root < self.winfo_rooty() + self.winfo_height()
        ):
            self._on_close()
            return "break"

    def destroy(self):
        """! @brief Dismiss the popup once and release its Tk resources.
        @param self Instance of CityWeatherDetailsPopup.
        """
        if self._closed:
            return
        self._closed = True
        if self.grab_current() is self:
            self.grab_release()
        super().destroy()

    def render(self, state):
        """! @brief Update the same popup after time selection, unit changes or refreshed data.
        @param self Instance of CityWeatherDetailsPopup.
        @param state Latest presentation state for the associated weather layer.
        """
        details = state.details
        if details is None:
            return
        self._title.configure(text=details.name)
        self._time.configure(text=city_time_label(state))

        def value(number, kind):
            return weather_value(number, kind, self._imperial())

        when = details.selected_at.astimezone().strftime("%a %I:%M %p %Z").replace(" 0", " ")
        self._summary.configure(
            text=f"At {when}: {value(details.temperature_k, 'temperature')} · Wind {value(details.wind_speed_m_s, 'wind')}\n"
            f"Precipitation in selected {state.hours}h window: {value(details.precipitation_m, 'precipitation')}"
        )
        stamp = (
            details.fetched_at.astimezone().strftime("%I:%M %p").lstrip("0")
            if details.fetched_at
            else "unknown"
        )
        self._source.configure(
            text=f"{'Weather forecast' if state.period == 'future' else 'Recent weather estimates'} · Updated {stamp}\n— means unavailable; hourly amounts cover the preceding hour\nWeather data provider: Open-Meteo"
        )
        self._table.delete(*self._table.get_children())
        for row in details.hours:
            row_id = self._table.insert(
                "",
                tk.END,
                values=(
                    row.valid_at.astimezone().strftime("%a %I:%M %p").replace(" 0", " "),
                    value(row.temperature_k, "temperature"),
                    value(row.wind_speed_m_s, "wind"),
                    value(row.precipitation_m, "precipitation"),
                ),
            )
            if row.valid_at == details.selected_at:
                self._table.selection_set(row_id)
                self._table.see(row_id)
