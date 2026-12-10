# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Tk weather controls consume immutable UI state and emit semantic requests."""

import tkinter as tk
from functools import partial

from frontends.common.weather_overlay_format import (
    city_time_label,
    model_legend,
    model_status,
    route_weather_label,
)
from frontends.tk import navigation_rail_surface
from frontends.tk.touch_button import TouchButton
from ui.ui_widget import UiWidget
from ui.weather.weather_overlay_controls_if import WeatherOverlayControlsIf
from ui.weather.weather_overlay_request_handler_if import WeatherOverlayRequestHandlerIf
from ui.weather.weather_overlay_state import (
    CityWeatherOverlayState,
    ModelWeatherOverlayState,
    RouteWeatherOverlayState,
)

from .city_weather_controls import CityWeatherControls
from .city_weather_details_popup import CityWeatherDetailsPopup
from .navigation_weather_popup import WeatherPopupPositioning, weather_panel_label


class NavigationRouteWeather(WeatherPopupPositioning, WeatherOverlayControlsIf, UiWidget):
    """! @brief Own weather widgets only; providers, workers and map commands stay outside Tk."""

    def __init__(self, host, theme, unit_system):
        """! @brief Retain navigation weather presentation dependencies. @param self View.
        @param host Navigation shell supplying the active Tk presentation.
        @param theme Current UI theme used for rendering.
        @param unit_system Display unit system. Incoming normalized values remain in SI units.
        """
        self._host, self._theme, self._unit_system = host, theme, unit_system
        self._handler: WeatherOverlayRequestHandlerIf | None = None
        self._city_state = CityWeatherOverlayState()
        self._model_state, self._route_state = (
            ModelWeatherOverlayState(),
            RouteWeatherOverlayState(),
        )
        self._panel = self._popup = self._city_banner = None
        self._city_details_popup = None
        self._city_controls = None

    def set_weather_overlay_request_handler(self, handler: WeatherOverlayRequestHandlerIf | None):
        """! @brief Connect a contract-implementing request consumer to the controls. @param self Instance.
        @param handler Semantic request consumer, or None to disable actions.
        @exception TypeError A non-None consumer lacks the weather overlay request contract.
        """
        if handler is not None and not isinstance(handler, WeatherOverlayRequestHandlerIf):
            raise TypeError("Weather controls require WeatherOverlayRequestHandlerIf")
        if handler is not self._handler:
            self._close_popup()
            self._destroy_city_details()
        self._handler = handler

    def set_city_weather_state(self, state):
        """! @brief Present selected hourly city values. @param self Instance.
        @param state Complete city overlay snapshot, with Kelvin, m/s or metres.
        """
        self._city_state = state
        self._render()
        self._render_city_details()

    def set_model_weather_state(self, state):
        """! @brief Present a full-area forecast raster and SI legend. @param self Instance.
        @param state Complete model heatmap snapshot.
        """
        self._model_state = state
        self._render()

    def set_route_weather_state(self, state):
        """! @brief Present weather at estimated route arrival times. @param self Instance.
        @param state Complete route checkpoint snapshot in SI units.
        """
        self._route_state = state
        self._render()

    def attach(self, panel):
        """! @brief Attach a compact menu and a caption without changing map height. @param self Instance.
        @param panel ORC panel whose presentation is being composed or updated.
        """
        self._panel = panel
        panel.set_weather_menu_callbacks(self._render, self._close_popup)
        ui = self._theme().ui
        self._button = tk.Button(
            panel.weather_controls_parent,
            text="Weather ▾",
            command=self._toggle_popup,
            bg=ui.control_background,
            fg=ui.text,
            relief=tk.FLAT,
            bd=0,
            highlightthickness=0,
            font=navigation_rail_surface.NAVIGATION_TOOLBAR_FONT,
            padx=6,
        )
        self._button.pack(side=tk.RIGHT, padx=4)
        self._city_banner = tk.Label(
            panel.weather_caption_parent,
            bg=ui.control_background,
            fg=ui.text,
            font=("Sans", 10),
            justify=tk.LEFT,
            anchor="w",
            padx=8,
            pady=5,
        )
        if self._handler is not None:
            self._handler.request_navigation_visible(True)
        self._render()
        self._render_city_details()
        for delay in (300, 1200, 2500, 5000, 10000):
            self._host.schedule_ui_callback(delay, self._replay_if_visible)

    def hide(self):
        """! @brief Dismiss transient widgets and emit navigation lifecycle intent. @param self Instance."""
        self._close_popup()
        self._destroy_city_details()
        if self._city_banner is not None:
            try:
                self._city_banner.destroy()
            except tk.TclError:
                pass
            self._city_banner = None
        if self._panel is not None:
            self._panel.set_weather_menu_callbacks(None, None)
        self._panel = None
        if self._handler is not None:
            self._handler.request_navigation_visible(False)

    def close(self):
        """! @brief Disconnect the view; the application composition owns controller cleanup. @param self Instance."""
        self.hide()
        self._handler: WeatherOverlayRequestHandlerIf | None = None

    def _destroy_city_details(self):
        if self._city_details_popup is not None:
            self._city_details_popup.destroy()
            self._city_details_popup = None

    def _close_city_details(self):
        if self._handler is not None:
            self._handler.request_city_details(None)
        self._destroy_city_details()

    def _render_city_details(self):
        state = self._city_state
        if self._panel is None or not state.enabled or not state.visible or state.details is None:
            self._destroy_city_details()
            return
        if self._city_details_popup is None:
            self._close_popup()
            self._panel.close_radar_menu()
            self._city_details_popup = CityWeatherDetailsPopup(
                self._panel,
                state,
                ui=self._theme().ui,
                imperial=lambda: self._unit_system().value == "imperial",
                on_close=self._close_city_details,
            )
        else:
            self._city_details_popup.render(state)

    def _replay_if_visible(self):
        if self._panel is not None and self._handler is not None:
            self._handler.request_replay()

    def _toggle_popup(self):
        if self._popup is not None:
            self._close_popup()
            return
        if self._panel is None:
            return
        self._panel.close_radar_menu()
        ui = navigation_rail_surface.navigation_rail_theme(self._panel, self._theme().ui)
        popup = self._popup = tk.Toplevel(self._panel, bg=ui.surface)
        popup.withdraw()
        navigation_rail_surface.draw_rail_backdrop(popup, lambda: ui)
        popup.overrideredirect(True)
        root = self._panel.winfo_toplevel()
        popup.transient(root)
        self._weather_compact = False
        body = self._popup_body = tk.Frame(popup, bg=ui.surface, padx=12, pady=10)
        body.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        body.grid_columnconfigure(0, weight=1)

        label = partial(weather_panel_label, foreground=ui.text)

        def button(parent, text, command, *, width=None):
            widget = TouchButton(parent, text, command, ui, width, outlined=True)
            if root.winfo_height() <= 520:
                widget.configure(height=42)
            return widget

        title = tk.Frame(body, bg=ui.surface)
        title.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        tk.Label(
            title,
            text="Weather",
            bg=ui.surface,
            fg=ui.text,
            font=("Sans", 14, "bold"),
        ).pack(side=tk.LEFT)
        button(title, "Close  ×", self._close_popup, width=110).pack(side=tk.RIGHT)
        tabs = tk.Frame(body, bg=ui.surface)
        tabs.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self._weather_tabs, self._weather_pages = {}, {}
        for column, (key, caption) in enumerate(
            (("map", "Map"), ("route", "Route"), ("cities", "Cities"))
        ):
            tabs.grid_columnconfigure(column, weight=1, uniform="weather-tabs")
            tab = button(tabs, caption, partial(self._show_weather_tab, key))
            tab.grid(row=0, column=column, sticky="ew", padx=3)
            self._weather_tabs[key] = tab
            page = tk.Frame(
                body,
                bg=ui.surface_alt,
                padx=8,
                pady=6,
                highlightthickness=1,
                highlightbackground=ui.border,
            )
            page.grid(row=2, column=0, sticky="nsew")
            self._weather_pages[key] = page
        map_tab, route_tab, city_tab = (
            self._weather_pages[key] for key in ("map", "route", "cities")
        )
        self._map_status = label(map_tab, "", height=2, primary=True)
        self._legend = tk.Frame(map_tab, bg=ui.surface_alt)
        self._legend.pack(fill=tk.X, pady=4)
        self._radar_var = tk.BooleanVar(popup, value=self._panel.radar_enabled)
        self._radar_toggle = button(
            map_tab,
            "Radar overlay",
            partial(self._toggle_value, self._radar_var, self._toggle_radar),
        )
        self._radar_toggle.pack(fill=tk.X, pady=3)
        self._map_var = tk.StringVar(popup, value=self._model_state.kind)
        label(map_tab, "Model forecast · contiguous U.S.")
        choices = tk.Frame(map_tab, bg=ui.surface_alt)
        choices.pack(fill=tk.X, pady=3)
        self._model_buttons = {}
        for column, (kind, caption) in enumerate(
            (("off", "Off"), ("temperature", "Temperature"), ("wind", "Wind speed"))
        ):
            choices.grid_columnconfigure(column, weight=1, uniform="model-choices")
            choice = button(
                choices, caption, partial(self._choose_model, kind) if self._handler else None
            )
            choice.grid(row=0, column=column, sticky="ew", padx=3)
            self._model_buttons[kind] = (choice, caption)
        button(
            map_tab, "Refresh model overlay", self._refresh_map_weather if self._handler else None
        ).pack(fill=tk.X, pady=4)
        self._enabled_var = tk.BooleanVar(popup, value=self._route_state.enabled)
        self._route_toggle = button(
            route_tab,
            "Weather on my route",
            partial(self._toggle_value, self._enabled_var, self._set_enabled)
            if self._handler
            else None,
        )
        self._route_toggle.pack(fill=tk.X, pady=3)
        self._layer_vars, self._layer_buttons = {}, {}
        layer_row = tk.Frame(route_tab, bg=ui.surface_alt)
        layer_row.pack(fill=tk.X, pady=3)
        for column, (key, caption) in enumerate(
            (("temperature", "Temperature"), ("rain", "Precip %"), ("wind", "Wind"))
        ):
            var = self._layer_vars[key] = tk.BooleanVar(
                popup, value=key in self._route_state.layers
            )
            layer_row.grid_columnconfigure(column, weight=1, uniform="route-layers")
            choice = button(
                layer_row,
                caption,
                partial(self._toggle_value, var, self._set_layers) if self._handler else None,
            )
            choice.grid(row=0, column=column, sticky="ew", padx=3)
            self._layer_buttons[key] = (choice, caption)
        label(route_tab, "Weather at estimated arrivals · no live traffic or stops")
        self._status_label = label(route_tab, "", height=2, primary=True)
        details = tk.Frame(route_tab, bg=ui.surface_alt)
        details.pack(fill=tk.X, pady=3)
        self._details = tk.Text(
            details,
            height=4,
            width=1,
            wrap=tk.WORD,
            bg=ui.surface,
            fg=ui.text,
            relief=tk.FLAT,
            font=("Sans", 12),
            state=tk.DISABLED,
            bd=0,
            highlightthickness=0,
        )
        arrows = tk.Frame(details, bg=ui.surface_alt)
        arrows.pack(side=tk.RIGHT, fill=tk.Y, padx=(6, 0))
        for text, delta in (("▲", -3), ("▼", 3)):
            button(
                arrows,
                text,
                lambda amount=delta: self._details.yview_scroll(amount, "units"),
                width=56,
            ).pack()
        self._details.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._status_label.pack_configure(before=self._route_toggle)
        details.pack_configure(after=self._status_label)
        button(
            route_tab,
            "Refresh route forecast",
            self._refresh_route_weather if self._handler else None,
        ).pack(fill=tk.X, pady=4)
        if self._handler is not None:
            self._city_controls = CityWeatherControls(
                city_tab, self._handler, self._city_state, ui, compact=root.winfo_height() <= 520
            )
        else:
            label(city_tab, "City weather is unavailable.")
        self._city_playback_bar = tk.Frame(popup, bg=ui.surface, padx=12, pady=6)
        self._city_playback_time = tk.Label(
            self._city_playback_bar,
            bg=ui.surface,
            fg=ui.text,
            font=("Sans", 13),
            anchor="w",
            wraplength=480,
        )
        self._city_playback_time.pack(side=tk.LEFT, fill=tk.X, expand=True)
        button(self._city_playback_bar, "■ Stop", self._stop_city_playback, width=110).pack(
            side=tk.RIGHT
        )
        popup.bind("<Escape>", lambda _event: self._close_popup())
        popup.bind("<Button-1>", self._outside_popup_press, add="+")
        self._show_weather_tab("map")
        popup.update_idletasks()
        self._position_weather_popup()
        popup.deiconify()
        popup.lift()
        if not self._weather_compact:
            popup.grab_set()
            popup.focus_set()

    def _show_weather_tab(self, key):
        self._weather_tab = key
        self._weather_pages[key].tkraise()
        for name, tab in self._weather_tabs.items():
            tab.configure_button(selected=name == key)
        self._render()

    def _stop_city_playback(self):
        if self._popup is not None and self._handler is not None:
            self._handler.request_city_playback(False)

    def _toggle_value(self, variable, callback):
        if self._popup is not None:
            variable.set(not variable.get())
            callback()

    def _choose_model(self, kind):
        if self._popup is not None:
            self._map_var.set(kind)
            self._select_map_weather()

    def _select_map_weather(self):
        if self._handler is not None:
            self._handler.request_model_selection(self._map_var.get())

    def _refresh_map_weather(self):
        if self._handler is not None:
            self._handler.request_model_refresh()

    def _refresh_route_weather(self):
        if self._handler is not None:
            self._handler.request_route_refresh()

    def _set_enabled(self):
        if self._handler is not None:
            self._handler.request_route_enabled(self._enabled_var.get())

    def _set_layers(self):
        if self._handler is not None:
            self._handler.request_route_layers(
                frozenset(key for key, var in self._layer_vars.items() if var.get())
            )

    def _toggle_radar(self):
        self._panel.set_radar_enabled(self._radar_var.get())

    def _render(self):
        if self._city_banner is not None:
            cities = self._city_state
            if cities.enabled:
                field = {
                    "temperature": "TEMPERATURE",
                    "wind": "WIND SPEED",
                    "precipitation": "PRECIPITATION",
                }[cities.kind]
                period = (
                    "RECENT HISTORY · Estimated weather" if cities.period == "past" else "FORECAST"
                )
                caption = city_time_label(cities) if cities.points else cities.status.split(":")[0]
                self._city_banner.configure(
                    text=f"{field} · {period}\n{caption}",
                    wraplength=max(140, min(380, self._panel.map_width - 32)),
                )
                self._city_banner.place(x=12, y=8)
                self._city_banner.lift()
            else:
                self._city_banner.place_forget()
        if self._popup is None:
            return
        if self._city_controls is not None:
            self._city_controls.set_state(self._city_state)
        self._map_status.configure(text=model_status(self._model_state))
        if self._handler is not None:
            for child in self._legend.winfo_children():
                child.destroy()
            for label, rgb in model_legend(
                self._model_state, self._unit_system().value == "imperial"
            ):
                tk.Label(
                    self._legend,
                    text=label,
                    bg="#" + "".join(f"{v:02x}" for v in rgb),
                    fg="#ffffff"
                    if sum(c * w for c, w in zip(rgb, (0.299, 0.587, 0.114), strict=True)) < 140
                    else "#101820",
                    font=("Sans", 10),
                    padx=4,
                    pady=6,
                ).pack(side=tk.LEFT)
        self._map_var.set(self._model_state.kind)
        self._enabled_var.set(self._route_state.enabled)
        self._radar_toggle.configure_button(
            selected=self._panel.radar_enabled,
            text="✓ Radar overlay on" if self._panel.radar_enabled else "Radar overlay off",
        )
        self._route_toggle.configure_button(
            selected=self._route_state.enabled,
            text="✓ Weather on my route" if self._route_state.enabled else "Weather on my route",
        )
        for kind, (button, caption) in self._model_buttons.items():
            selected = kind == self._model_state.kind
            button.configure_button(selected=selected, text=f"✓ {caption}" if selected else caption)
        for key, (button, caption) in self._layer_buttons.items():
            selected = key in self._route_state.layers
            self._layer_vars[key].set(selected)
            button.configure_button(selected=selected, text=f"✓ {caption}" if selected else caption)
        self._status_label.configure(text=self._route_state.status)
        self._radar_var.set(self._panel.radar_enabled)
        lines = []
        for index, forecast in enumerate(self._route_state.points, 1):
            arrival = forecast.arrival.astimezone().strftime("%I:%M %p").lstrip("0")
            lines.append(
                f"{index} · ~{arrival} · {forecast.condition}\n{route_weather_label(forecast, self._route_state.layers, self._unit_system().value == 'imperial')}"
            )
        self._details.configure(state=tk.NORMAL)
        self._details.delete("1.0", tk.END)
        self._details.insert("1.0", "\n".join(lines))
        self._details.configure(state=tk.DISABLED)
        self._city_playback_time.configure(text=city_time_label(self._city_state))
        self._set_city_compact(
            self._weather_tab == "cities" and self._city_state.enabled and self._city_state.playing
        )

    def _close_popup(self):
        popup, self._popup = self._popup, None
        if self._city_controls is not None:
            self._city_controls.close()
            self._city_controls = None
        if popup is not None:
            try:
                if popup.grab_current() is popup:
                    popup.grab_release()
                popup.destroy()
            except tk.TclError:
                pass

        # Preserve master's UI-thread cleanup of Tcl variable owners.
        for name in ("_radar_var", "_map_var", "_enabled_var"):
            if name in self.__dict__:
                setattr(self, name, None)
        if "_layer_vars" in self.__dict__:
            self._layer_vars.clear()
