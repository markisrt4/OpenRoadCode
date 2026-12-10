# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Navigation-screen lifecycle for the integrated orcUi Tk frontend."""

from __future__ import annotations

from collections.abc import Callable

from frontends.tk.tk_screen import TkScreen
from frontends.tk.tk_screen_host_if import TkScreenHostIf
from ui.adsb.aircraft_details_ui_if import (
    AircraftDetailsRequestHandlerIf,
    AircraftSelectionSourceIf,
)
from ui.automotive.automotive_telemetry_profile import AutomotiveTelemetryProfile
from ui.navigation import (
    MapRequestHandlerIf,
    RouteRequestHandlerIf,
    RouteSimulationRequestHandlerIf,
)
from ui.navigation.map_controls_drawer_ui import MapControlsDrawerRequestHandlerIf
from ui.navigation.map_platform_if import MapPlatform, MapPlatformControlIf
from ui.navigation.map_runtime_if import MapPresentationRequestHandlerIf, MapRuntimeIf
from ui.navigation.map_ui_if import GeoPoint
from ui.navigation.navigation_experience_if import NavigationExperienceRequestHandlerIf
from ui.navigation.navigation_places_request_handler_if import (
    NavigationPlacesFactoryIf,
    NavigationPlacesRequestHandlerIf,
)
from ui.navigation.saved_places_settings_if import SavedPlaceKey
from ui.navigation.waze_request_handler_if import WazeRequestHandlerIf
from ui.screen_ui_if import ScreenId
from ui.system.online_mode_if import OnlineModeIf
from ui.theme import ThemeBundle
from ui.tooltip_if import TooltipFactoryIf
from ui.ui_action import UiAction
from ui.weather.radar_controls_if import RadarControlsIf
from ui.weather.radar_request_handler_if import RadarRequestHandlerIf
from ui.weather.radar_ui_if import RadarUiState

from .aircraft_details_rail import AircraftDetailsRail
from .navigation_panel import NavigationPanel
from .saved_place_map_picker import SavedPlaceMapPicker
from .screen_builders import build_navigation_screen


class NavigationScreen(TkScreen, RadarControlsIf):
    """! @brief Own the NAVIGATION destination and its transient map presentation."""

    SCREEN_ID = ScreenId("NAVIGATION")

    def __init__(
        self,
        host: TkScreenHostIf,
        *,
        map_runtime: MapRuntimeIf,
        places_factory: NavigationPlacesFactoryIf,
        map_request_handler: MapRequestHandlerIf,
        route_request_handler: RouteRequestHandlerIf,
        route_simulation_handler: RouteSimulationRequestHandlerIf,
        theme_bundle: Callable[[], ThemeBundle],
        telemetry_profile_request: (Callable[[AutomotiveTelemetryProfile], None] | None),
        on_back: Callable[[], None],
        route_weather=None,
        drawer_handler: MapControlsDrawerRequestHandlerIf | None = None,
        online_mode: OnlineModeIf | None = None,
        tooltip_factory: TooltipFactoryIf | None = None,
        map_platform: MapPlatformControlIf | None = None,
        waze_handler: WazeRequestHandlerIf | None = None,
        experience_handler: NavigationExperienceRequestHandlerIf | None = None,
        on_show: Callable[[], None] = lambda: None,
        aircraft_handler: AircraftDetailsRequestHandlerIf | None = None,
        aircraft_source: AircraftSelectionSourceIf | None = None,
        map_presentation: MapPresentationRequestHandlerIf | None = None,
    ) -> None:
        """! @brief Bind the navigation shell, map runtime, and feature-scoped request contracts.
        @param self Instance of NavigationScreen.
        @param host Local service host or address.
        @param map_runtime Runtime that owns map renderer lifecycle.
        @param places_factory Factory producing a feature-scoped navigation places session.
        @param map_request_handler Sink for semantic map camera and gesture requests.
        @param route_request_handler Sink for route start and cancellation requests.
        @param route_simulation_handler Sink for route simulation controls.
        @param theme_bundle Current palette and theme assets.
        @param telemetry_profile_request Optional callback requesting the profile for the active
            screen.
        @param on_back Callback invoked when the user requests back navigation.
        @param route_weather Presentation adapter for weather along the active route.
        @param drawer_handler Sink for map controls drawer requests.
        @param online_mode Application policy for enabling or disabling online operations.
        @param tooltip_factory Factory creating tooltip request bindings for the active view.
        @param map_platform Map platform state and request contract.
        @param waze_handler Sink for Waze launch and destination requests.
        @param experience_handler Sink for semantic navigation experience requests.
        @param on_show Run any composition action when the navigation screen mounts.
        @param aircraft_handler Sink for semantic aircraft tracking and navigation requests.
        @param aircraft_source Aircraft presentation source bound to the screen.
        @exception TypeError The places factory lacks the required session factory contract.
        """
        super().__init__(self.SCREEN_ID)
        if not isinstance(places_factory, NavigationPlacesFactoryIf):
            raise TypeError("Navigation requires NavigationPlacesFactoryIf")
        self._places_factory = places_factory
        self._places_session: NavigationPlacesRequestHandlerIf | None = None
        self._route_weather = route_weather
        self._online_mode = online_mode
        self._tooltip_factory = tooltip_factory
        self._host = host
        self._map_runtime = map_runtime
        self._map_presentation = map_presentation
        self._retained_places = None
        self._experience_handler = experience_handler
        self._experience_controls = None
        self._waze_handler = waze_handler
        self._on_show = on_show
        self._map_platform = map_platform
        self._platform_generation = 0
        self._map_started = False
        self._pending_platform = None
        self._last_platform = MapPlatform.MAPLIBRE
        self._map_request_handler = map_request_handler
        self._route_request_handler = route_request_handler
        self._route_simulation_handler = route_simulation_handler
        self._theme_bundle = theme_bundle
        self._telemetry_profile_request = telemetry_profile_request
        self._on_back = on_back
        self._radar_handler: RadarRequestHandlerIf | None = None
        self._radar_state = RadarUiState()
        self._panel: NavigationPanel | None = None
        self._aircraft_handler = aircraft_handler
        self._aircraft_source = aircraft_source
        self._aircraft_rail: AircraftDetailsRail | None = None
        self._drawer_handler = drawer_handler
        self._drawer_controller: MapControlsDrawerRequestHandlerIf | None = None

    def _close_places_session(self) -> None:
        session = self._places_session
        self._places_session = None
        if session is not None:
            session.close()

    def show_saved_place_picker(
        self,
        key: SavedPlaceKey,
        save: Callable[[GeoPoint], bool],
        cancel: Callable[[], None],
    ) -> None:
        """Show a map-center confirmation for the current Navigation visit."""
        if self._panel is None:
            return
        if self._map_platform is not None:
            self.request_map_platform(MapPlatform.MAPLIBRE)
        picker = SavedPlaceMapPicker(
            self._panel,
            key,
            self._theme_bundle(),
            self._panel.saved_destination_map_center,
            save,
            cancel,
        )
        picker.grid(row=3, column=0, sticky="ew", pady=(4, 0))

    def request_places_drawer(self) -> None:
        """! @brief Toggle place controls on the mounted navigation panel.
        @param self Instance of NavigationScreen.
        """
        if self._panel is not None and self._panel._experience_controls is not None:
            self._panel._experience_controls.toggle_drawer("places")

    def request_search_places(self, category, transit) -> None:
        """! @brief Search for places in the requested category.
        @param self Instance of NavigationScreen.
        @param category POI category to search.
        @param transit Transit mode filter for the search.
        """
        if self._panel is not None:
            self._panel._experience_controls.show_drawer("places")
            self._panel._start_poi_search(category, transit)

    def request_select_place(self, place) -> None:
        """! @brief Select a discovered place for presentation.
        @param self Instance of NavigationScreen.
        @param place Selected point of interest.
        """
        if self._panel is not None:
            self._panel.request_show_place(place)

    def request_clear_places(self) -> None:
        """! @brief Clear place search and selection on the mounted panel.
        @param self Instance of NavigationScreen.
        """
        if self._panel is not None:
            self._panel._clear_poi_search()

    def request_saved_destination(self, key) -> None:
        """! @brief Navigate to a saved Home or Work location.
        @param self Instance of NavigationScreen.
        @param key Saved destination key, home or work.
        """
        if self._panel is not None:
            self._panel._destination_shortcut(key)

    def request_map_platform(self, platform) -> None:
        """! @brief Send the platform request immediately or retain it until the map mounts.
        @param self Instance of NavigationScreen.
        @param platform Requested map renderer platform.
        """
        if self._map_started:
            self._map_platform.request_platform(platform)
        else:
            self._pending_platform = platform

    def set_radar_request_handler(self, handler: RadarRequestHandlerIf | None):
        """! @brief Bind radar actions to an explicit UI request contract.
        @param self Instance of NavigationScreen.
        @param handler Radar request consumer, or None to disable actions.
        @exception TypeError A non-None handler does not implement the radar request contract.
        """
        if handler is not None and not isinstance(handler, RadarRequestHandlerIf):
            raise TypeError("Radar controls require RadarRequestHandlerIf")
        self._radar_handler = handler

    def set_radar_state(self, state: RadarUiState) -> None:
        """! @brief Present a complete snapshot without accessing a weather controller.
        @param self Instance of NavigationScreen.
        @param state Immutable radar replay snapshot.
        """
        previous = self._radar_state
        self._radar_state = state
        if self._panel is not None:
            self._panel.apply_radar_state(state)
        if state.status != previous.status:
            self._host.set_screen_status(state.status)

    def show(self) -> None:
        """! @brief Build NAVIGATION content and start its embedded map renderer.
        @param self Instance of NavigationScreen.
        @exception TypeError The places factory returned a session without the request handler contract.
        """
        if self._panel is not None:
            self.hide()
        self._on_show()
        self._host.activate_screen(self)
        self._host.clear_screen_content()
        self._host.set_screen_title("NAVIGATION")

        self._platform_generation += 1
        self._map_started = False
        self._platform_status = None

        self._close_places_session()
        session = self._places_factory.create()
        if not isinstance(session, NavigationPlacesRequestHandlerIf):
            raise TypeError("Navigation places require NavigationPlacesRequestHandlerIf")
        self._places_session = session
        drawer_controller = self._drawer_handler
        if drawer_controller is not None:
            drawer_controller.request_map_controls_expanded(False)
        self._drawer_controller = drawer_controller
        try:
            self._panel = build_navigation_screen(
                self._host.screen_parent,
                map_request_handler=self._map_request_handler,
                places_handler=self._places_session,
                drawer_handler=drawer_controller,
                online_mode=self._online_mode,
                tooltip_factory=self._tooltip_factory,
                map_platform=self._map_platform,
                waze_handler=self._waze_handler,
                experience_handler=self._experience_handler,
                route_request_handler=self._route_request_handler,
                route_simulation_handler=self._route_simulation_handler,
                on_back=self._on_back,
                theme=self._theme_bundle(),
                radar_enabled=self._radar_state.enabled,
                radar_frame_time=self._radar_state.frame_time,
                radar_palette=self._radar_state.palette,
                on_radar_palette_changed=(
                    self._change_radar_palette if self._radar_handler is not None else None
                ),
                on_radar_toggle=self._toggle_radar if self._radar_handler is not None else None,
                on_radar_previous=self._radar_previous if self._radar_handler is not None else None,
                on_radar_next=self._radar_next if self._radar_handler is not None else None,
                on_radar_live=self._radar_live if self._radar_handler is not None else None,
                on_radar_play=self._radar_play_pause,
                on_radar_seek=self._radar_seek,
                on_radar_speed=self._radar_set_speed,
                on_radar_source=self._change_radar_source,
            )
        except Exception:
            self._drawer_controller = None
            self._close_places_session()
            raise
        if drawer_controller is not None:
            drawer_controller.set_ui(self._panel)
        if self._aircraft_handler is not None:
            self._aircraft_rail = AircraftDetailsRail(
                self._host.screen_parent,
                self._panel,
                self._aircraft_handler,
                theme=self._theme_bundle().ui,
            )
            self._aircraft_handler.set_ui(self._aircraft_rail)
            self._poll_aircraft_selection(self._platform_generation)
        if self._retained_places is not None:
            self._panel.restore_places(self._retained_places)
        self.set_radar_state(self._radar_state)
        if self._radar_handler is not None:
            self._radar_handler.request_navigation_visible(True)
        if self.__dict__.get("_route_weather") is not None:
            self._route_weather.attach(self._panel)

        if self._telemetry_profile_request is not None:
            self._telemetry_profile_request(AutomotiveTelemetryProfile.BACKGROUND)

        self._host.screen_parent.update_idletasks()
        self._start_map_renderer()
        if self._map_platform is not None:
            self._poll_platform(self._platform_generation)
        if self._radar_handler is not None and self._radar_state.enabled:
            for delay_ms in (300, 700, 1200, 2500, 5000, 10000):
                self._host.schedule_ui_callback(delay_ms, self._refresh_map_radar)

    def _poll_aircraft_selection(self, generation: int) -> None:
        if generation != self._platform_generation or self._panel is None:
            return
        if self._aircraft_source is None or self._aircraft_handler is None:
            return
        for _ in range(32):
            icao = self._aircraft_source.poll()
            if icao is None:
                break
            self._aircraft_handler.request_aircraft_selection(icao)
        self._host.schedule_ui_callback(100, lambda: self._poll_aircraft_selection(generation))

    def _detach_aircraft_rail(self) -> None:
        if self.__dict__.get("_aircraft_handler") is not None:
            self._aircraft_handler.set_ui(None)
        if self.__dict__.get("_aircraft_rail") is not None:
            self._aircraft_rail.destroy()
            self._aircraft_rail = None

    def handle_ui_action(self, action: UiAction) -> bool:
        """! @brief Handle supported up or down actions on the current navigation panel.
        @param self Instance of NavigationScreen.
        @param action Requested UiAction operation.
        @return True if the mounted panel consumed the action.
        """
        panel = self._panel
        if panel is None or action not in (UiAction.NAVIGATE_UP, UiAction.NAVIGATE_DOWN):
            return False
        panel.change_zoom(1 if action is UiAction.NAVIGATE_DOWN else -1)
        return True

    def hide(self) -> None:
        """! @brief Stop transient navigation resources when navigating away.
        @param self Instance of NavigationScreen.
        """
        if self._map_platform is not None and self._panel is not None:
            self._last_platform = self._map_platform.state.requested
        self._map_started = False
        self._pending_platform = None
        self._platform_generation = self.__dict__.get("_platform_generation", 0) + 1
        if self._radar_handler is not None:
            self._radar_handler.request_navigation_visible(False)
        if self._panel is not None:
            self._panel.close_radar_menu()
            self._panel._sync_renderer_camera()
            self._retained_places = self._panel.retain_places()
            self._panel.close_places()
            self._panel.close_tooltips()
        if self.__dict__.get("_route_weather") is not None:
            self._route_weather.hide()
        self._close_places_session()
        self._map_runtime.stop()
        self._detach_aircraft_rail()
        self._panel = None
        drawer_controller = self.__dict__.get("_drawer_controller")
        if drawer_controller is not None:
            drawer_controller.set_ui(None)
        self._drawer_controller = None

    def close(self) -> None:
        """! @brief Disconnect transient weather widgets when the application exits.
        @param self Instance of NavigationScreen.
        """
        self._platform_generation = self.__dict__.get("_platform_generation", 0) + 1
        if self.__dict__.get("_map_platform") is not None:
            self._map_platform.close()
        if self._panel is not None:
            self._panel._sync_renderer_camera()
            self._panel.close_places()
            self._panel.close_tooltips()
        self._close_places_session()
        self._detach_aircraft_rail()
        self._panel = None
        drawer_controller = self.__dict__.get("_drawer_controller")
        if drawer_controller is not None:
            drawer_controller.set_ui(None)
        self._drawer_controller = None
        self._radar_handler = None
        if self.__dict__.get("_route_weather") is not None:
            self._route_weather.close()

    def _refresh_map_radar(self) -> None:
        if self._panel is not None and self._radar_handler is not None:
            self._radar_handler.request_replay()

    def _start_map_renderer(self) -> None:
        panel = self._panel
        if panel is None:
            return

        try:
            if self._map_platform is not None:
                width, height = panel.map_host_size
                self._map_platform.resize(width, height, panel.winfo_toplevel().winfo_id())
            self._map_runtime.launch(panel.map_host_window_id)
            self._map_started = True
            if self.__dict__.get("_map_presentation") is not None:
                generation = self._platform_generation
                for delay_ms in (150, 500, 1200, 2600):
                    self._host.schedule_ui_callback(
                        delay_ms, lambda revision=generation: self._replay_map(revision)
                    )
            target = self._pending_platform or self._last_platform
            self._pending_platform = None
            if self._map_platform is not None and target is not self._map_platform.state.requested:
                self._map_platform.request_platform(target)
        except (OSError, RuntimeError) as error:
            print(f"WARNING: map renderer: {type(error).__name__}: {error}")

    def _replay_map(self, generation: int) -> None:
        if (
            generation == self._platform_generation
            and self._map_started
            and self._map_presentation is not None
        ):
            self._map_presentation.request_replay_map_presentation()

    def _poll_platform(self, generation: int) -> None:
        if generation != self._platform_generation or self._panel is None:
            return
        width, height = self._panel.map_host_size
        self._map_platform.resize(width, height, self._panel.winfo_toplevel().winfo_id())
        state = self._map_platform.state
        self._panel.apply_map_platform_state(state)
        status = state.status.replace("MapLibre", "Map")
        if status != self._platform_status:
            self._platform_status = status
            self._host.set_screen_status(status)
        self._host.schedule_ui_callback(500, lambda: self._poll_platform(generation))

    @property
    def radar_enabled(self) -> bool:
        """! @brief Return requested visibility from the most recent UI snapshot.
        @param self Instance of NavigationScreen.
        @return Requested visibility from the most recent UI snapshot.
        """
        return self._radar_state.enabled

    def set_radar_enabled(self, enabled: bool) -> None:
        """! @brief Emit a visibility request shared by Home and Weather shortcuts.
        @param self Instance of NavigationScreen.
        @param enabled True to enable the named feature.
        """
        if self._radar_handler is not None:
            self._radar_handler.request_enabled(enabled)

    def _toggle_radar(self, enabled):
        self.set_radar_enabled(enabled)

    def _radar_previous(self):
        if self._radar_handler is not None:
            self._radar_handler.request_previous()

    def _radar_next(self):
        if self._radar_handler is not None:
            self._radar_handler.request_next()

    def _radar_live(self):
        if self._radar_handler is not None:
            self._radar_handler.request_live()

    def _radar_seek(self, index):
        if self._radar_handler is not None:
            self._radar_handler.request_seek(index)

    def _radar_play_pause(self):
        if self._radar_handler is not None:
            self._radar_handler.request_play_pause()

    def _radar_set_speed(self, speed):
        if self._radar_handler is not None:
            self._radar_handler.request_speed(speed)

    def _change_radar_palette(self, palette):
        if self._radar_handler is not None:
            self._radar_handler.request_palette(palette)

    def _change_radar_source(self, forecast):
        if self._radar_handler is not None:
            self._radar_handler.request_source(forecast)
