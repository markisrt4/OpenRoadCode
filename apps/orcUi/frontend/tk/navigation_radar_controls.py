# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Weather-radar controls shared with the navigation panel."""

import tkinter as tk

from frontends.tk.navigation_rail_surface import NAVIGATION_TOOLBAR_FONT
from ui.weather.radar_ui_if import RadarPalette

from .radar_replay_panel import RadarReplayPanel


class NavigationRadarControls:
    """! @brief Build radar widgets and handle frame, palette, and visibility controls."""

    @property
    def weather_controls_parent(self):
        """! @brief Return the Tk container reserved for sibling weather controls.
        @param self Instance of NavigationRadarControls.
        """
        return self._radar_button.master

    @property
    def weather_caption_parent(self):
        """! @brief Return the Tk container for captions above the native map window.
        @param self Instance of NavigationRadarControls.
        """
        return self._map_host.master

    @property
    def map_width(self):
        """! @brief Return the map's current width for caption wrapping.
        @param self Instance of NavigationRadarControls.
        """
        return self._map_host.winfo_width()

    @property
    def radar_enabled(self):
        """! @brief Return the radar visibility used by sibling weather controls.
        @param self Instance of NavigationRadarControls.
        """
        return self._radar_enabled

    def set_radar_enabled(self, enabled):
        """! @brief Emit the existing semantic radar visibility action when it changes.
        @param self Instance of NavigationRadarControls.
        @param enabled True to enable the named feature.
        """
        if bool(enabled) != self._radar_enabled:
            self._toggle_radar()

    def apply_radar_state(self, state):
        """! @brief Render a radar UI snapshot without emitting request callbacks.
        @param self Instance of NavigationRadarControls.
        @param state Current state snapshot supplied by the bound presentation contract.
        """
        self._radar_enabled, self._radar_frame_time = state.enabled, state.frame_time
        self._radar_times, self._radar_index = state.times, state.index
        self._radar_playing, self._radar_forecast = state.playing, state.forecast
        self._radar_loading, self._radar_speed = state.loading, state.speed
        self._radar_palette = state.palette
        self._radar_data_status = state.data_status
        self._radar_refreshed_at = state.refreshed_at
        self._radar_status = state.status
        classic_var = getattr(self, "_classic_radar_var", None)
        if classic_var is not None:
            classic_var.set(state.palette == RadarPalette.CLASSIC)
        self._render_radar_state()

    def set_weather_menu_callbacks(self, on_visibility, close_menu):
        """! @brief Connect or disconnect sibling Tk popover synchronization.
        @param self Instance of NavigationRadarControls.
        @param on_visibility Receive weather menu visibility changes.
        @param close_menu Callback for dismissing the weather menu.
        """
        self._on_weather_visibility_changed = on_visibility
        self._close_weather_menu = close_menu

    def _build_radar_controls(self, bar: tk.Frame) -> None:
        ui = self._theme_bundle.ui
        self._radar_button = None
        if self._on_radar_toggle is None:
            return
        self._radar_replay_panel = None
        self._radar_loading = False
        self._radar_button = tk.Button(
            bar,
            text="Timeline ▾",
            bg=ui.control_background,
            fg=ui.text,
            activebackground=ui.control_active,
            activeforeground=ui.control_text,
            relief=tk.FLAT,
            bd=0,
            highlightthickness=0,
            font=NAVIGATION_TOOLBAR_FONT,
            padx=8,
            pady=4,
            command=self._toggle_radar_menu,
        )
        self._classic_radar_var = tk.BooleanVar(value=self._radar_palette is RadarPalette.CLASSIC)
        self._radar_quick_toggle = tk.Button(
            bar,
            text="Radar Off",
            command=self._toggle_radar,
            bg=ui.control_background,
            activebackground=ui.control_active,
            activeforeground=ui.control_text,
            relief=tk.FLAT,
            bd=0,
            highlightthickness=1,
            highlightcolor=ui.accent_primary,
            font=NAVIGATION_TOOLBAR_FONT,
            width=9,
            padx=6,
            pady=3,
            cursor="hand2",
        )
        self._radar_button.pack(side=tk.RIGHT, padx=(4, 0), pady=3)
        self._radar_quick_toggle.pack(side=tk.RIGHT, padx=(4, 0), pady=3)
        self._add_tooltip(self._radar_button, "Open radar playback, forecast, and display options")
        self._add_tooltip(self._radar_quick_toggle, "Show or hide radar on the map")
        self._render_radar_state()

    def _toggle_radar_menu(self) -> None:
        if self._radar_replay_panel is not None:
            self.close_radar_menu()
            return
        close_weather = self.__dict__.get("_close_weather_menu")
        if close_weather is not None:
            close_weather()
        self._radar_replay_panel = RadarReplayPanel(
            self,
            self._radar_button,
            on_play=self._on_radar_play,
            on_seek=self._on_radar_seek,
            on_live=self._on_radar_live,
            on_close=self.close_radar_menu,
            on_palette=self._set_classic_palette,
            classic=self._radar_palette is RadarPalette.CLASSIC,
            on_speed=self._set_radar_speed,
            speed_value=self._radar_speed,
            ui=self._theme_bundle.ui,
            on_source=self._on_radar_source,
            on_toggle=self._toggle_radar,
            on_zoom=self._set_radar_zoom,
            zoom_value=getattr(self, "_zoom_level", 16.5),
        )
        self._render_radar_state()

    def _set_radar_zoom(self, zoom: float) -> None:
        if self._request_handler is None:
            return
        self._zoom_level = zoom
        self._zoom_text.set(f"{zoom:.1f}")
        self._request_handler.request_zoom(zoom)
        self._schedule_active_poi_refresh()
        self._render_radar_state()

    def close_radar_menu(self) -> None:
        """! @brief Dismiss the timeline without changing radar visibility.
        @param self Instance of NavigationRadarControls.
        """
        popup = getattr(self, "_radar_replay_panel", None)
        if popup is not None:
            popup.destroy()
            self._radar_replay_panel = None

    def _set_classic_palette(self, classic: bool) -> None:
        self._classic_radar_var.set(classic)
        self._toggle_radar_palette()

    def _set_radar_speed(self, speed: float) -> None:
        self._radar_speed = speed
        if self._on_radar_speed is not None:
            self._on_radar_speed(speed)

    def set_radar_timeline(
        self, times, index, playing: bool = False, forecast: bool = False
    ) -> None:
        """! @brief Update the timeline and its playback state from the radar controller.
        @param self Instance of NavigationRadarControls.
        @param times Available radar frame timestamps ordered for replay.
        @param index Index of the current radar timeline frame.
        @param playing Whether radar frame replay is active.
        @param forecast Whether the radar timeline shows forecast frames.
        """
        self._radar_times = times
        self._radar_index = index
        self._radar_playing = playing
        self._radar_forecast = forecast
        self._render_radar_state()

    def set_radar_loading(self, loading: bool) -> None:
        """! @brief Show when playback is waiting for forecast tiles.
        @param self Instance of NavigationRadarControls.
        @param loading Whether radar data is currently being fetched.
        """
        self._radar_loading = loading
        self._render_radar_state()

    def _toggle_radar(self) -> None:
        self._radar_enabled = not self._radar_enabled
        self._render_radar_state()
        if self._on_radar_toggle is not None:
            self._on_radar_toggle(self._radar_enabled)

    def _toggle_radar_palette(self) -> None:
        self._radar_palette = (
            RadarPalette.CLASSIC if self._classic_radar_var.get() else RadarPalette.UNIVERSAL
        )
        if self._on_radar_palette_changed is not None:
            self._on_radar_palette_changed(self._radar_palette)

    def set_radar_frame_time(self, frame_time: int | None) -> None:
        """! @brief Show the timestamp of the radar frame currently on the map.
        @param self Instance of NavigationRadarControls.
        @param frame_time Timestamp of the radar frame currently displayed.
        """
        self._radar_frame_time = frame_time
        self._render_radar_state()

    def _render_radar_state(self) -> None:
        if self._radar_button is None:
            return
        ui = self._theme_bundle.ui
        if hasattr(self, "_radar_visible_var"):
            self._radar_visible_var.set(self._radar_enabled)
        self._radar_quick_toggle.configure(
            text="Radar On" if self._radar_enabled else "Radar Off",
            fg=ui.accent_success if self._radar_enabled else ui.text,
            bg=ui.surface if self._radar_enabled else ui.control_background,
            highlightbackground=ui.accent_primary if self._radar_enabled else ui.border,
        )
        popup = getattr(self, "_radar_replay_panel", None)
        if popup is not None:
            popup.render(
                self._radar_times,
                self._radar_index,
                enabled=self._radar_enabled,
                playing=self._radar_playing,
                forecast=self._radar_forecast,
                loading=self._radar_loading,
                data_status=getattr(self, "_radar_data_status", ""),
                refreshed_at=getattr(self, "_radar_refreshed_at", None),
                classic=self._radar_palette is RadarPalette.CLASSIC,
                speed=self._radar_speed,
                status=getattr(self, "_radar_status", ""),
                zoom_value=getattr(self, "_zoom_level", 16.5),
            )

        callback = self.__dict__.get("_on_weather_visibility_changed")
        if callback is not None:
            callback()
