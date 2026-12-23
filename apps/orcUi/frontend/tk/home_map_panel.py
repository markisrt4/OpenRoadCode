# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Compact map host used by the ORC home screen."""

from __future__ import annotations

import math
import os
import tkinter as tk
from collections.abc import Callable

from apps.orcUi.theme_runtime import theme_bundle as packaged_theme_bundle
from ui.navigation import MapRequestHandlerIf
from ui.navigation.navigation_places_request_handler_if import NavigationCameraState
from ui.theme import ThemeBundle, ThemeMode
from ui.ui_widget import UiWidget

from .map_disabled_placeholder import MapDisabledPlaceholder
from .native_map_input import bind_native_map_input


class HomeMapPanel(tk.Frame, UiWidget):
    """! @brief Provide the HOME navigation card and its native renderer host."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        map_request_handler: MapRequestHandlerIf,
        theme: ThemeBundle | None = None,
        in_process: bool = False,
        observe_camera: Callable[[], NavigationCameraState | None] | None = None,
        radar_enabled: Callable[[], bool] = lambda: False,
        on_radar_toggle: Callable[[bool], None] | None = None,
    ) -> None:
        """! @brief Build the Home map hosting area and its themed chrome.
        @param self Instance of HomeMapPanel.
        @param parent Tk widget that owns the new child.
        @param in_process Whether the native renderer runs inside the application.
        @param observe_camera Optional owner-thread camera state callback.
        @param map_request_handler Sink for semantic map camera and gesture requests.
        @param theme Current UI theme used for rendering.
        @param radar_enabled Whether radar overlay is enabled at construction.
        @param on_radar_toggle Callback handling the radar toggle request from the map controls.
        """
        self._theme = theme or packaged_theme_bundle(ThemeMode.DARK)
        ui = self._theme.ui
        super().__init__(
            parent,
            bg=ui.surface,
            highlightthickness=1,
            highlightcolor=ui.border,
            highlightbackground=ui.border,
        )
        self._request_handler = map_request_handler
        self._radar_enabled = radar_enabled
        self._on_radar_toggle = on_radar_toggle
        self._map_disabled_label: MapDisabledPlaceholder | None = None
        self._map_host: tk.Frame
        self._build()
        self.stop_input: Callable[[], None] = lambda: None
        if in_process and observe_camera is not None and self._map_disabled_label is None:
            self._bind_input(observe_camera)
        if not in_process:
            self._schedule_renderer_refresh()

    def _bind_input(self, observe: Callable[[], NavigationCameraState | None]) -> None:
        handler = self._request_handler

        def zoom(delta: float) -> None:
            camera = observe()
            if camera is not None:
                handler.request_zoom(max(1, min(22, camera.zoom + delta)))

        def rotate(degrees: float) -> None:
            camera = observe()
            if camera is not None:
                handler.request_bearing((camera.bearing_rad + math.radians(degrees)) % math.tau)

        def pitch(degrees: float) -> None:
            camera = observe()
            if camera is not None:
                handler.request_pitch(
                    max(0, min(math.pi / 3, camera.pitch_rad + math.radians(degrees)))
                )

        self.stop_input = bind_native_map_input(
            self._map_host,
            handler,
            disable_follow=lambda: handler.request_follow(False),
            change_zoom=zoom,
            rotate=rotate,
            change_pitch=pitch,
            refresh=lambda: None,
            closed=lambda: False,
        )

    @property
    def map_host_window_id(self) -> int:
        """! @brief Expose the native window identifier for the embedded map.
        @param self Instance of HomeMapPanel.
        @return The native window identifier for the embedded map.
        """
        self.update_idletasks()
        return self._map_host.winfo_id()

    def set_theme_bundle(self, theme: ThemeBundle) -> None:
        """! @brief Apply the active CSS-derived theme to the map host chrome.
        @param self Instance of HomeMapPanel.
        @param theme Current UI theme used for rendering.
        """
        self._theme = theme
        ui = theme.ui
        self.configure(bg=ui.surface, highlightcolor=ui.border, highlightbackground=ui.border)
        self._map_host.configure(bg=ui.background)
        if self._map_disabled_label is not None:
            self._map_disabled_label.set_theme_bundle(theme)
        self._radar_button.configure(bg=ui.control_background)
        self._render_radar_state()

    def _build(self) -> None:
        self.grid_rowconfigure(0, weight=1)
        self._radar_button = tk.Button(
            self,
            text="RADAR",
            command=self._toggle_radar,
            bg=self._theme.ui.control_background,
            fg=self._theme.ui.text,
            relief=tk.FLAT,
            font=("Sans", 10, "bold"),
            padx=10,
            pady=5,
            bd=0,
            highlightthickness=0,
            state=tk.NORMAL if self._on_radar_toggle is not None else tk.DISABLED,
        )
        self._radar_button.place(relx=1.0, x=-8, y=8, anchor="ne")
        self._render_radar_state()
        self.grid_columnconfigure(0, weight=1)
        # The native map renderer paints over this host. Keep the host itself
        # neutral and let MapLibre own the actual map palette.
        self._map_host = tk.Frame(self, bg=self._theme.ui.background)
        self._map_host.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        if os.environ.get("ORC_NO_NATIVE_MAP") == "1" or os.environ.get("ORC_NO_OPENGL") == "1":
            self._map_disabled_label = MapDisabledPlaceholder(self._map_host, self._theme)
        self._radar_button.lift()

    def _toggle_radar(self) -> None:
        if self._on_radar_toggle is not None:
            self._on_radar_toggle(not self._radar_enabled())
            self._render_radar_state()

    def _render_radar_state(self) -> None:
        enabled = self._radar_enabled()
        self._radar_button.configure(
            text="☁ ON" if enabled else "☁ OFF",
            fg=self._theme.ui.accent_success if enabled else self._theme.ui.text_muted,
            relief=tk.SUNKEN if enabled else tk.FLAT,
        )

    def _schedule_renderer_refresh(self) -> None:
        # PUB/SUB drops commands until the newly launched renderer has joined.
        # Replay a few times so a host-window switch cannot strand the renderer
        # at its default camera if the first state message arrives too early.
        for delay_ms in (300, 700, 1200):
            self.after(delay_ms, self._refresh_renderer_state)

    def _refresh_renderer_state(self) -> None:
        refresh = getattr(self._request_handler, "refresh_renderer_state", None)
        if refresh is not None:
            refresh()
        self._radar_button.lift()
