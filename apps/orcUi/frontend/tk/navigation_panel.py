# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Full navigation panel for the integrated ORC cockpit UI."""

from __future__ import annotations

import logging
import math
import tkinter as tk
from collections.abc import Callable

from apps.orcUi.theme_runtime import theme_bundle as packaged_theme_bundle
from frontends.tk.tooltip import TkTooltip
from ui.navigation import (
    MapControlsDrawerRequestHandlerIf,
    MapControlsDrawerState,
    MapControlsDrawerUiIf,
    MapRequestHandlerIf,
    RouteRequestHandlerIf,
    RouteRequestHandlerStub,
    RouteSimulationRequestHandlerIf,
)
from ui.navigation.map_platform_if import MapPlatform, MapPlatformControlIf, MapPlatformState
from ui.navigation.navigation_experience_if import NavigationExperienceRequestHandlerIf
from ui.navigation.navigation_places_request_handler_if import (
    NavigationCameraState,
    NavigationPlacesRequestHandlerIf,
)
from ui.navigation.poi_models import PoiCategory, TransitMode
from ui.navigation.waze_request_handler_if import WazeRequestHandlerIf
from ui.system.online_mode_if import OnlineModeIf
from ui.theme import ThemeBundle, ThemeMode
from ui.tooltip_if import TooltipFactoryIf
from ui.ui_widget import UiWidget
from ui.weather.radar_ui_if import RadarPalette

from .navigation_panel_camera import NavigationCameraControls
from .navigation_panel_layout import build_navigation_panel, log_map_allocation
from .navigation_places_controls import NavigationPlacesControls
from .navigation_radar_controls import NavigationRadarControls

_LOG = logging.getLogger("navigation.poi.ui")


class NavigationPanel(
    NavigationPlacesControls,
    NavigationRadarControls,
    NavigationCameraControls,
    MapControlsDrawerUiIf,
    tk.Frame,
    UiWidget,
):
    """! @brief Map host, navigation controls, and nearby POI discovery."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        map_request_handler: MapRequestHandlerIf,
        route_request_handler: RouteRequestHandlerIf | None = None,
        route_simulation_handler: RouteSimulationRequestHandlerIf | None = None,
        places_handler: NavigationPlacesRequestHandlerIf,
        drawer_handler: MapControlsDrawerRequestHandlerIf,
        on_back: Callable[[], None] | None = None,
        theme_bundle: ThemeBundle | None = None,
        online_mode: OnlineModeIf | None = None,
        tooltip_factory: TooltipFactoryIf | None = None,
        map_platform: MapPlatformControlIf | None = None,
        observe_camera: Callable[[], NavigationCameraState | None] | None = None,
        waze_handler: WazeRequestHandlerIf | None = None,
        experience_handler: NavigationExperienceRequestHandlerIf | None = None,
        radar_enabled: bool = False,
        radar_frame_time: int | None = None,
        radar_palette: RadarPalette = RadarPalette.UNIVERSAL,
        on_radar_palette_changed: Callable[[RadarPalette], None] | None = None,
        on_radar_toggle: Callable[[bool], None] | None = None,
        on_radar_previous: Callable[[], None] | None = None,
        on_radar_next: Callable[[], None] | None = None,
        on_radar_live: Callable[[], None] | None = None,
        on_radar_play: Callable[[], None] | None = None,
        on_radar_seek: Callable[[int], None] | None = None,
        on_radar_speed: Callable[[float], None] | None = None,
        on_radar_source: Callable[[bool], None] | None = None,
    ) -> None:
        """! @brief Build navigation widgets and connect their request contracts. @param self View.
        @param parent Tk widget that owns the navigation panel.
        @exception TypeError The places handler does not implement the required request contract.
        @param observe_camera Optional owner-thread camera state callback.
        @param map_request_handler Sink for semantic map camera and gesture requests.
        @param route_request_handler Sink for route start and cancellation requests.
        @param route_simulation_handler Sink for route simulation controls.
        @param places_handler Sink that executes semantic place requests.
        @param drawer_handler Sink for map controls drawer requests.
        @param on_back Callback invoked when the user requests back navigation.
        @param theme_bundle Current palette and theme assets.
        @param online_mode Application policy for enabling or disabling online operations.
        @param tooltip_factory Factory creating tooltip request bindings for the active view.
        @param map_platform Map platform state and request contract.
        @param waze_handler Sink for Waze launch and destination requests.
        @param experience_handler Sink for semantic navigation experience requests.
        @param radar_enabled Whether radar overlay is enabled at construction.
        @param radar_frame_time Timestamp associated with the displayed radar frame.
        @param radar_palette Identifier of the radar overlay's current color palette.
        @param on_radar_palette_changed Callback handling the radar palette changed request from
            the map controls. @param on_radar_toggle Callback handling the radar toggle request from the map controls.
        @param on_radar_previous Callback handling the radar previous request from the map
            controls. @param on_radar_next Callback handling the radar next request from the map controls.
        @param on_radar_live Callback handling the radar live request from the map controls.
        @param on_radar_play Callback handling the radar play request from the map controls.
        @param on_radar_seek Callback handling the radar seek request from the map controls.
        @param on_radar_speed Callback handling the radar speed request from the map controls.
        @param on_radar_source Callback handling the radar source request from the map controls.
        """
        if not isinstance(places_handler, NavigationPlacesRequestHandlerIf):
            raise TypeError("Navigation places require NavigationPlacesRequestHandlerIf")
        self._theme_bundle = theme_bundle or packaged_theme_bundle(ThemeMode.DARK)
        super().__init__(parent, bg=self._theme_bundle.ui.background)
        del on_back
        self._request_handler = map_request_handler
        self._experience_handler = experience_handler
        self._experience_controls = None
        self._navigation_drawer_visible = False
        self._waze_handler = waze_handler
        self._waze_button = None
        self._map_platform = map_platform
        self._observe_camera = observe_camera
        self._terrain_active = False
        self._map_follow_enabled = True
        self._platform_toggle = None
        self._drawer_handler = drawer_handler
        self._drawer_state = MapControlsDrawerState()
        self._tooltip_factory = tooltip_factory
        self._tooltips = []
        self._radar_enabled = radar_enabled
        self._radar_frame_time = radar_frame_time
        self._radar_palette = radar_palette
        self._on_radar_palette_changed = on_radar_palette_changed
        self._on_radar_toggle = on_radar_toggle
        self._on_radar_previous = on_radar_previous
        self._on_radar_next = on_radar_next
        self._on_radar_live = on_radar_live
        self._on_radar_play = on_radar_play
        self._on_radar_seek = on_radar_seek
        self._on_radar_speed = on_radar_speed
        self._radar_times = ()
        self._radar_index = None
        self._radar_playing = False
        self._radar_speed = 1.0
        self._radar_forecast = False
        self._on_radar_source = on_radar_source
        self._route_request_handler = route_request_handler or RouteRequestHandlerStub()
        self._route_simulation_handler = route_simulation_handler
        self._places_handler = places_handler
        self._online_mode = online_mode
        self._poi_action_buttons = []
        self._earth_button = None
        self._poi_launching = False
        self._poi_action_request = None
        self._unsubscribe_online_mode = (
            online_mode.subscribe(lambda _online: self._refresh_poi_action_buttons())
            if online_mode is not None
            else lambda: None
        )
        self._closed = False
        self._places_closed = False
        self._stop_native_pointer: Callable[[], None] = lambda: None
        self._poi_poll_after_id: str | None = None
        self._poi_card: tk.Toplevel | None = None
        self._poi_search_after_id: str | None = None
        self._zoom_level = float(getattr(self._request_handler, "zoom_level", 16.5))
        self._zoom_text = tk.StringVar(value=f"{self._zoom_level:.1f}")
        self._pitch_rad = float(getattr(self._request_handler, "pitch_rad", math.radians(45.0)))
        self._dimension_text = tk.StringVar(value="2D" if self._pitch_rad > 0 else "3D")
        self._follow_enabled = bool(getattr(self._request_handler, "follow_enabled", True))
        self._shortcut_status = tk.StringVar(value="")
        self._guidance_instruction = tk.StringVar(value="")
        self._guidance_detail = tk.StringVar(value="")
        self._active_poi_render_category = ""
        self._active_poi_search: tuple[PoiCategory, TransitMode] | None = None
        self._route_active = False
        self._simulation_active = False
        self._map_host: tk.Frame
        self._follow_button: tk.Button
        self._radar_button: tk.Button | None = None
        self._simulate_button: tk.Button
        self._cancel_route_button: tk.Button
        self._map_controls: tk.Frame
        self._map_controls_rail: tk.Frame
        self._map_controls_toggle: tk.Button
        self._map_controls_handle: tk.Button
        self._build()
        if observe_camera is None:
            self._schedule_renderer_refresh()
        self._poi_poll_after_id = self.after(100, self._poll_poi_events)

    def apply_map_platform_state(self, state: MapPlatformState) -> None:
        """! @brief Apply local 3D camera controls. @param self View. @param state Map platform snapshot."""
        if self._platform_toggle is not None:
            self._platform_toggle.set_state(state)
        # Keep host geometry stable while the embedded WebGL surface starts.
        terrain = state.requested is MapPlatform.CESIUM
        if terrain and not self._terrain_active:
            self._map_follow_enabled = self._follow_enabled
        elif self._terrain_active and not terrain:
            self.set_follow_enabled(self._map_follow_enabled)
        self._terrain_active = terrain
        self._follow_button.configure(state="disabled" if state.busy else "normal")
        self._apply_layer_controls(state.layer_controls, terrain and not state.busy)
        if state.busy:
            self._map_retry_button.place_forget()
            self._loading_cover.configure(text="Loading Terrain…" if terrain else "Loading map…")
            self._loading_cover.grid()
            self._loading_cover.lift()
        elif state.error:
            self._loading_cover.configure(
                text=f"Map unavailable\n\n{state.error}",
                wraplength=max(180, self._map_host.winfo_width() - 48),
            )
            self._loading_cover.grid()
            self._loading_cover.lift()
            self._map_retry_button.place(relx=0.5, rely=0.75, anchor="center")
            self._map_retry_button.lift()
        else:
            self._map_retry_button.place_forget()
            self._loading_cover.grid_remove()
        if terrain:
            self.set_follow_enabled(state.follow_enabled)
            self._zoom_text.set("—")
            self._dimension_text.set("2D/3D")
        else:
            self._zoom_text.set(f"{self._zoom_level:.1f}")
            self._dimension_text.set("2D" if self._pitch_rad > 0 else "3D")

    @property
    def map_host_window_id(self) -> int:
        """! @brief Expose the native window identifier for the embedded map. @param self View.
        @return The native window identifier for the embedded map.
        """
        self.update_idletasks()
        return self._map_host.winfo_id()

    @property
    def map_host_size(self) -> tuple[int, int]:
        """! @brief Return allocated native host dimensions in pixels. @param self View.
        @return Allocated native host dimensions in pixels.
        """
        return max(1, self._map_host.winfo_width()), max(1, self._map_host.winfo_height())

    def set_theme_bundle(self, theme_bundle: ThemeBundle) -> None:
        """! @brief Apply the new theme to the current presentation. @param self View.
        @param theme_bundle Current palette and theme assets.
        """
        self.close_tooltips()
        self.close_radar_menu()
        self._theme_bundle = theme_bundle
        self.configure(bg=theme_bundle.ui.background)
        for child in self.winfo_children():
            child.destroy()
        self._poi_card = None
        self._earth_button = None
        self._build()

    def set_map_request_handler(self, handler: MapRequestHandlerIf | None) -> None:
        """! @brief Connect or clear the handler for semantic map requests. @param self View.
        @param handler Request consumer, or None to disconnect it.
        """
        if handler is not None:
            self._request_handler = handler

    def set_follow_enabled(self, enabled: bool) -> None:
        """! @brief Update the map's vehicle-follow presentation. @param self View.
        @param enabled True to enable the named feature.
        """
        self._follow_enabled = enabled
        ui = self._drawer_theme
        self._follow_button.configure(
            text="◉  Follow  On" if enabled else "○  Follow  Off",
            fg=ui.accent_primary if enabled else ui.control_text,
            bg=ui.control_active if enabled else ui.control_background,
            highlightbackground=ui.accent_primary if enabled else ui.border,
        )

    def set_map_controls_drawer_state(self, state: MapControlsDrawerState) -> None:
        """! @brief Render the complete drawer visibility state. @param self View.
        @param state Current MapControlsDrawerState snapshot.
        """
        self._drawer_state = state
        if not hasattr(self, "_map_controls"):
            return
        if state.expanded:
            self._map_controls.place(relx=1.0, anchor="ne", width=224, relheight=1.0)
            self._map_controls_rail.pack(fill=tk.BOTH, expand=True, padx=8, pady=(4, 8))
            self._map_controls.lift()
        else:
            self._map_controls_rail.pack_forget()
            self._map_controls.place_forget()
        if state.expanded or self.__dict__.get("_navigation_drawer_visible", False):
            self._map_controls_handle.place_forget()
        else:
            self._map_controls_handle.place(
                in_=self._map_host,
                relx=1.0,
                rely=0.0,
                y=4,
                anchor="ne",
                width=140,
                height=44,
            )
            self._map_controls_handle.lift()
        self.after_idle(self._refresh_renderer_state)
        self.after_idle(self._log_map_allocation)

    def _log_map_allocation(self, event=None) -> None:
        log_map_allocation(self, event)

    def set_navigation_drawer_visible(self, visible: bool) -> None:
        """! @brief Avoid overlapping drawers. @param self View. @param visible Whether places are visible."""
        self._navigation_drawer_visible = visible
        if visible:
            self._drawer_handler.request_map_controls_expanded(False)
            self._map_controls_handle.place_forget()
        else:
            self.close_radar_menu()
            self.set_map_controls_drawer_state(self._drawer_state)

    def close_places(self) -> None:
        """! @brief Cancel pending view callbacks and close its places session once. @param self View."""
        card = self.__dict__.get("_poi_card")
        if card is not None and card.winfo_exists():
            card.destroy()
        if self._places_closed:
            return
        self._places_closed = True
        self._stop_native_pointer()
        controls = self.__dict__.get("_experience_controls")
        if controls is not None:
            controls.destroy()
            self._experience_controls = None
        self._unsubscribe_online_mode()
        for name in ("_poi_poll_after_id", "_poi_search_after_id"):
            callback_id = getattr(self, name)
            if callback_id is not None:
                try:
                    self.after_cancel(callback_id)
                except tk.TclError:
                    pass
                setattr(self, name, None)
        self._places_handler.close()

    def destroy(self) -> None:
        """! @brief Release navigation presentation callbacks and children once. @param self View."""
        if self._closed:
            return
        self._closed = True
        self.close_tooltips()
        try:
            self.close_radar_menu()
            self.close_places()
        finally:
            try:
                super().destroy()
            finally:
                # Retired panels can survive in callbacks/cycles until a worker
                # triggers GC. Their Tcl resources must be released now, on the
                # UI thread, after the widgets using them have been destroyed.
                for name in (
                    "_zoom_text",
                    "_dimension_text",
                    "_shortcut_status",
                    "_guidance_instruction",
                    "_guidance_detail",
                    "_classic_radar_var",
                    "_earth_icon",
                    "_earth_offline_icon",
                    "_earth_button",
                    "_poi_card",
                ):
                    if name in self.__dict__:
                        setattr(self, name, None)
                self._poi_action_buttons.clear()

    def _build(self) -> None:
        build_navigation_panel(self)
        if self._observe_camera is not None:
            self._bind_native_pointer()

    def _add_tooltip(self, widget: tk.Misc, text: str) -> None:
        if self._tooltip_factory is not None:
            ui = self._theme_bundle.ui
            self._tooltips.append(
                TkTooltip(
                    widget,
                    text,
                    self._tooltip_factory,
                    background=ui.surface_alt,
                    foreground=ui.text,
                )
            )

    def close_tooltips(self) -> None:
        """! @brief Close mounted tooltip sessions before hiding or rebuilding widgets. @param self View."""
        for tooltip in self._tooltips:
            tooltip.close()
        self._tooltips.clear()

    def _schedule_renderer_refresh(self) -> None:
        for delay_ms in (300, 700, 1200):
            self.after(delay_ms, self._refresh_renderer_state)

    def _refresh_renderer_state(self) -> None:
        refresh = getattr(self._request_handler, "refresh_renderer_state", None)
        if refresh is not None:
            refresh()

    def _update_simulation_button(self) -> None:
        if hasattr(self, "_cancel_route_button"):
            self._cancel_route_button.configure(
                state=tk.NORMAL if self._route_active else tk.DISABLED
            )
        if not hasattr(self, "_simulate_button"):
            return
        if self._route_simulation_handler is None or not self._route_active:
            self._simulate_button.configure(text="Simulate", state=tk.DISABLED)
            return
        self._simulate_button.configure(
            text="Stop simulation" if self._simulation_active else "Simulate",
            state=tk.NORMAL,
        )

    def _cancel_route(self) -> None:
        try:
            if self._simulation_active and self._route_simulation_handler is not None:
                self._route_simulation_handler.request_stop_route_simulation()
            self._route_request_handler.request_cancel_route()
        except Exception as error:
            self._shortcut_status.set(f"Cancel route failed: {error}")
            return
        self._route_active = False
        self._simulation_active = False
        self._guidance_instruction.set("")
        self._guidance_detail.set("")
        self._shortcut_status.set("Route cancelled")
        self._update_simulation_button()

    def _toggle_route_simulation(self) -> None:
        handler = self._route_simulation_handler
        if handler is None or not self._route_active:
            self._shortcut_status.set("No active route to simulate")
            return
        try:
            if self._simulation_active:
                handler.request_stop_route_simulation()
                self._simulation_active = False
                self._shortcut_status.set("Route simulation stopped")
            else:
                handler.request_start_route_simulation(time_scale=60.0)
                self._simulation_active = True
                self._shortcut_status.set("Simulating route at 60×")
        except Exception as error:
            self._shortcut_status.set(f"Simulation failed: {error}")
            self._simulation_active = False
        self._update_simulation_button()

    def set_route_guidance(
        self,
        *,
        instruction: str | None,
        distance_to_maneuver_m: float | None,
        distance_remaining_m: float | None,
        off_route: bool,
        route_complete: bool,
    ) -> None:
        """! @brief Render current route instruction, distances, and route status. @param self View.
        @param instruction Current instruction text, or None when no guidance is displayed.
        @param distance_to_maneuver_m Distance to the next maneuver in metres, or None when
            unavailable. @param distance_remaining_m Remaining route distance in metres, or None when
            unavailable. @param off_route Whether guidance reports that the vehicle has left the route.
        @param route_complete Whether guidance reports the route complete.
        """
        if route_complete:
            self._route_active = False
            self._simulation_active = False
            self._update_simulation_button()
            self._guidance_instruction.set("Arrived")
            self._guidance_detail.set("")
            return
        self._route_active = True
        self._update_simulation_button()
        self._guidance_instruction.set(instruction or "Route active")
        details: list[str] = []
        if distance_to_maneuver_m is not None:
            details.append(_format_distance(distance_to_maneuver_m))
        if distance_remaining_m is not None:
            details.append(f"{_format_distance(distance_remaining_m)} remaining")
        if off_route:
            details.append("OFF ROUTE")
        self._guidance_detail.set("  •  ".join(details))


def _format_distance(distance_m: float) -> str:
    if distance_m < 1609.344:
        feet = max(0, round(distance_m * 3.28084 / 50.0) * 50)
        return f"{feet:.0f} ft"
    return f"{distance_m / 1609.344:.1f} mi"
