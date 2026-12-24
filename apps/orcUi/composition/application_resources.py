# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Own top-level ORC runtime startup, lifecycle, and resource cleanup."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from apps.launchers.cesium_embedded_viewer import CesiumEmbeddedViewer
from apps.launchers.host_location_permission import HostLocationPermission
from apps.launchers.host_location_session import HostLocationSession
from apps.orcUi.application_runtime import OrcUiApplicationRuntime
from apps.orcUi.cesium_map_runtime import CesiumMapRuntime
from apps.orcUi.composition.android_app_view import AndroidAppView
from apps.orcUi.composition.core import CoreComposition
from apps.orcUi.composition.media import MediaComposition
from apps.orcUi.composition.navigation_places import NavigationPlacesFactory
from apps.orcUi.composition.radio import RadioComposition
from apps.orcUi.composition.road_speed_limit import RoadSpeedLimitComposition
from apps.orcUi.composition.waze import WazeComposition
from apps.orcUi.composition.weather import WeatherComposition
from apps.orcUi.frontend.tk.home_screen import HomeScreen
from apps.orcUi.frontend.tk.navigation_screen import NavigationScreen
from apps.orcUi.frontend.tk.offroad_screen import OffRoadScreen
from apps.orcUi.frontend.tk.orc_ui_app import OrcUiApp
from apps.orcUi.frontend.tk.settings_screen import SettingsScreen
from apps.orcUi.frontend.tk.vehicle_screen import VehicleScreen
from apps.orcUi.map_platform_requests import MapPlatformRequests
from apps.orcUi.performance_status import PerformanceStatusPresenter
from apps.orcUi.theme_runtime import theme_bundle
from common.resource_cleanup import ResourceCleanup, close_resources
from controllers.adsb.aircraft_map_focus import focus_aircraft
from controllers.adsb.aircraft_overlay_controller import AircraftOverlayController
from controllers.audio.linux_audio_settings import LinuxAudioSettings
from controllers.navigation.current_position import get_current_position
from controllers.navigation.host_location_settings_controller import HostLocationSettingsController
from controllers.navigation.location_sharing_controller import LocationSharingController
from controllers.navigation.route_overlay_controller import RouteOverlayController
from controllers.navigation.waze_gesture_controller import WazeGestureController
from controllers.system.software_update import CheckoutUpdates, SoftwareUpdateController
from controllers.weather.radar_replay_controller import RadarReplayController
from controllers.weather.weather_overlay_controller import WeatherOverlayController
from frontends.common.map_aircraft_overlay_ui import MapAircraftOverlayUi
from frontends.tk.games import GamesScreen
from frontends.tk.system.diagnostics_screen import DiagnosticsScreen
from services.common.system_performance_monitor import SystemPerformanceMonitor
from ui.calendar.calendar_presentation_if import AppointmentMonitorIf
from ui.navigation import GeoPoint
from ui.navigation.cesium_viewer_state import CesiumViewerState

if TYPE_CHECKING:
    from apps.orcUi.composition.vision import VisionComposition


StartupProgress = Callable[[str, str], None]


@dataclass(slots=True)
class OrcUiComposition:
    """! @brief Own every top-level object created for one ORC UI process."""

    core: CoreComposition
    runtime: OrcUiApplicationRuntime
    radio: RadioComposition
    media: MediaComposition
    games: GamesScreen
    weather: WeatherComposition
    vision: VisionComposition | None = None
    home: HomeScreen | None = None
    appointment_monitor: AppointmentMonitorIf | None = None
    navigation: NavigationScreen | None = None
    vehicle: VehicleScreen | None = None
    offroad: OffRoadScreen | None = None
    settings: SettingsScreen | None = None
    weather_overlays: WeatherOverlayController | None = None
    radar_replay: RadarReplayController | None = None
    road_speed_limit: RoadSpeedLimitComposition | None = None
    navigation_places: NavigationPlacesFactory | None = None
    performance: SystemPerformanceMonitor | None = None
    diagnostics: DiagnosticsScreen | None = None
    performance_status: PerformanceStatusPresenter | None = None
    host_location: HostLocationSettingsController | None = None
    host_location_session: HostLocationSession | None = None
    host_location_permission: HostLocationPermission | None = None
    location_sharing: LocationSharingController | None = None
    startup_progress: StartupProgress | None = None
    software_update: SoftwareUpdateController | None = None
    audio_settings: LinuxAudioSettings | None = None
    waze: WazeComposition | None = None
    android_app_view: AndroidAppView | None = None
    waze_app_view: AndroidAppView | None = None
    waze_gestures: WazeGestureController | None = None
    close_lighting: Callable[[], None] | None = None
    close_offroad: Callable[[], None] | None = None

    _closed: bool = field(default=False, init=False)

    @property
    def app(self) -> OrcUiApp:
        """! @brief Expose the shell created by core composition.
        @param self Instance of OrcUiComposition.
        @return The shell created by core composition.
        """
        return self.core.app

    def run(self, *, on_ui_ready: Callable[[], None] | None = None) -> None:
        """! @brief Run Tk, close every owned resource, then honor host lifecycle intent.
        @param self Instance of OrcUiComposition.
        @param on_ui_ready Optional callback invoked when Tk is ready.
        """
        with ResourceCleanup() as cleanup:
            cleanup.callback(self.close)
            _report(self.startup_progress, "runtime_start", "Starting background runtimes…")
            if self.performance is not None:
                self.performance.start()
            if self.performance_status is not None:
                self.performance_status.start()
            self.app.schedule_ui_callback(1500, self.runtime.start_background_apps)
            self.core.start()
            if self.vision is not None:
                self.vision.start()
            if self.software_update is not None:
                self.software_update.start()
            self._poll_route_start()
            _report(self.startup_progress, "ready", "OpenRoadCode UI ready")
            self.app.run(on_ui_ready=on_ui_ready)

        self.core.lifecycle.execute_requested_action()

    def _poll_route_start(self) -> None:
        if self._closed:
            return
        try:
            if self.core.route_request_handler.poll_route_start():
                self.app.set_screen_status("Appointment guidance started")
                self.app.navigate_to("NAVIGATION")
        except Exception:
            self.app.set_screen_status("Unable to start appointment guidance")
        finally:
            if not self._closed:
                self.app.schedule_ui_callback(100, self._poll_route_start)

    def close(self) -> None:
        """! @brief Attempt all owned cleanup once, including before the UI loop starts.
        @param self Instance of OrcUiComposition.
        """
        if self._closed:
            return
        self._closed = True
        close_resources(
            *([self.software_update.close] if self.software_update is not None else []),
            *([self.road_speed_limit.close] if self.road_speed_limit is not None else []),
            *([self.close_lighting] if self.close_lighting is not None else []),
            *([self.close_offroad] if self.close_offroad is not None else []),
            self.app.shutdown,
            *(
                resource.close
                for resource in (
                    self.audio_settings,
                    self.appointment_monitor,
                    self.waze_gestures,
                    self.android_app_view,
                    self.waze_app_view,
                    self.waze,
                    self.host_location,
                    self.host_location_permission,
                    self.location_sharing,
                    self.host_location_session,
                    self.performance_status,
                    self.performance,
                    self.vision,
                    self.navigation,
                    self.navigation_places,
                    self.radar_replay,
                    self.weather_overlays,
                )
                if resource is not None
            ),
            self.radio.close,
            self.games.shutdown,
            self.media.close,
            self.weather.close,
            self.core.close,
            self.runtime.close,
        )


def _report(
    progress: StartupProgress | None,
    stage: str,
    message: str,
) -> None:
    if progress is not None:
        progress(stage, message)


def initial_terrain_view() -> CesiumViewerState:
    """Use the current position or a neutral globe when no fix exists."""
    return CesiumViewerState(
        get_current_position() or GeoPoint(0.0, 0.0),
        label="3D map",
        destination_marker_visible=False,
    )


def create_audio_settings(app: OrcUiApp) -> LinuxAudioSettings | None:
    """! @brief Keep Linux audio configuration out of Android/Termux sessions.
    @param app Integrated ORC shell receiving the screen or runtime binding.
    @return Settings adapter on supported Linux hosts, otherwise None.
    """
    if os.environ.get("ORC_NO_AUDIO") == "1":
        return None
    if sys.platform == "linux" and not (
        os.environ.get("TERMUX_VERSION") or "/com.termux/" in os.environ.get("PREFIX", "")
    ):
        return LinuxAudioSettings(app)
    return None


def bind_settings_navigation(
    app: OrcUiApp, settings: SettingsScreen, audio: LinuxAudioSettings | None
) -> None:
    """! @brief Register Settings and the optional Linux audio action with the ORC shell.
    @param app Integrated ORC shell receiving the screen or runtime binding.
    @param settings Settings screen receiving the shell navigation action.
    @param audio Optional Linux audio settings adapter.
    """

    def open_settings() -> None:
        app.navigate_to("SETTINGS")

    app.set_settings_action(open_settings)
    if audio is not None:

        def open_bluetooth() -> None:
            open_settings()
            settings.show_bluetooth()

        audio.monitor_bluetooth(app.bind_bluetooth_settings(open_bluetooth))


def create_software_update(core: CoreComposition, app: OrcUiApp) -> SoftwareUpdateController:
    """! @brief Bind updates to the current online mode and lifecycle restart request.
    @param core Core composition providing the shell and shared runtime dependencies.
    @param app Integrated ORC shell receiving the screen or runtime binding.
    @return Update controller bound to online policy and the shell restart action.
    """
    online_mode = app.online_mode

    def restart_after_update() -> None:
        core.lifecycle.request_restart_ui()
        app.shutdown()

    return SoftwareUpdateController(
        CheckoutUpdates(Path(__file__).resolve().parents[3]),
        app,
        online=lambda: online_mode is not None and online_mode.online,
        offer=app.offer_software_update,
        report_error=lambda message: app.show_error("ORC update failed", message),
        restart=restart_after_update,
    )


def create_navigation_maps(
    core: CoreComposition, cleanup: ResourceCleanup, aircraft: AircraftOverlayController
) -> tuple[CesiumMapRuntime, MapPlatformRequests]:
    """Own the map runtime and bind the retained position, route, and POI overlays."""
    embedded_viewer = CesiumEmbeddedViewer(aircraft_state=lambda: aircraft.state)
    navigation_maps = CesiumMapRuntime(
        core.map_runtime,
        embedded_viewer,
        initial_view=initial_terrain_view,
        aircraft_camera=core.map_camera,
        aircraft_terrain_requirement=embedded_viewer.aircraft_camera_requirement(),
    )
    # In-process EarthForge owns its surface and uses native center-on follow.
    if getattr(core.map_runtime, "in_process", False) is not True:
        aircraft.attach_aircraft_camera(navigation_maps)
    cleanup.callback(navigation_maps.close)
    navigation_map_requests = MapPlatformRequests(
        core.map_camera.request_handler,
        lambda _name, _args, _kwargs: None,
        navigation_maps.update_poi_overlay,
        replay_native=core.map_camera.request_replay_map_presentation,
        on_camera_takeover=lambda: aircraft.request_selected_aircraft_follow(False),
    )
    core.map_camera.observe_position(navigation_maps.update_position)
    route_overlay = RouteOverlayController(navigation_maps.update_route_overlay)
    core.route_request_handler.observe_route(route_overlay.update_route)
    core.presentation.observe_route_guidance(route_overlay.update_guidance)
    if core.route_request_handler.active_route is not None:
        route_overlay.update_route(core.route_request_handler.active_route)
    if core.presentation.route_guidance is not None:
        route_overlay.update_guidance(core.presentation.route_guidance)
    return navigation_maps, navigation_map_requests


def bind_screen_telemetry(
    core: CoreComposition, home: HomeScreen, vehicle: VehicleScreen, offroad: OffRoadScreen
) -> None:
    """! @brief Bind retained telemetry and vehicle configuration to application screens.
    @param core Core composition providing the shell and shared runtime dependencies.
    @param home Home screen or its presentation contract.
    @param vehicle Vehicle screen or the current vehicle presentation supplied to the panel.
    @param offroad Off-road screen receiving retained telemetry.
    """
    app = core.app
    core.presentation.observe_vehicle(home.apply_vehicle_state)
    core.presentation.observe_trip(home.apply_trip_state)
    core.presentation.observe_position(home.apply_position_state)
    core.presentation.observe_position(app.set_position_state)
    core.presentation.observe_attitude(home.apply_attitude_state)
    core.presentation.observe_vehicle(vehicle.apply_vehicle_state)
    core.presentation.observe_trip(vehicle.apply_trip_state)
    core.presentation.observe_engine_analysis(vehicle.apply_engine_analysis)
    core.presentation.observe_position(vehicle.apply_position_state)
    core.presentation.observe_attitude(vehicle.apply_attitude_state)
    core.presentation.observe_position(offroad.apply_position_state)
    core.presentation.observe_attitude(offroad.apply_attitude_state)
    core.vehicle_configuration.observe(vehicle.set_vehicle_configuration)


def register_navigation_destinations(app: OrcUiApp) -> None:
    """! @brief Register the main menu, omitting intentionally disabled camera support.
    @param app Integrated ORC shell receiving the screen or runtime binding.
    """
    for destination in (
        "HOME",
        "NAVIGATION",
        "RADIO",
        "VEHICLE",
        "VISION",
        "MEDIA",
        "GAMES",
        "LIGHTING",
    ):
        if destination != "VISION" or os.environ.get("ORC_NO_CAMERA") != "1":
            app.register_navigation_destination(destination)


def create_aircraft_overlay(
    core: CoreComposition,
) -> tuple[AircraftOverlayController, Callable[[], None]]:
    """! @brief Compose aircraft presentation and the navigation action.
    @param core Core composition providing the shell and shared runtime dependencies.
    @return Aircraft overlay controller and the callback opening its map destination.
    """
    app = core.app
    aircraft_overlay = AircraftOverlayController(
        MapAircraftOverlayUi(core.map_camera.renderer_client),
        camera=core.map_camera.request_handler,
    )
    core.map_camera.observe_location(
        lambda snapshot: app.dispatch_ui(
            lambda: aircraft_overlay.update_vehicle_position(snapshot.point)
        )
    )
    core.map_camera.observe_manual_camera(
        lambda: app.dispatch_ui(lambda: aircraft_overlay.request_selected_aircraft_follow(False))
    )

    def open_aircraft_map() -> None:
        app.navigate_to("NAVIGATION")
        focus_aircraft(core.map_camera.request_handler, aircraft_overlay.state.aircraft)

    return aircraft_overlay, open_aircraft_map


def _configure_optional_vision(
    app: OrcUiApp, cleanup: ResourceCleanup, progress: StartupProgress | None
) -> VisionComposition | None:
    vision = None
    if os.environ.get("ORC_NO_CAMERA") == "1":
        _report(progress, "vision", "Vision subsystem intentionally disabled")
    else:
        from apps.orcUi.composition.vision import configure_vision

        vision = configure_vision(app)
        cleanup.callback(vision.close)
        _report(progress, "vision", "Vision subsystem loaded")
    return vision


def create_performance_diagnostics(
    app: OrcUiApp,
    navigation_maps: CesiumMapRuntime,
    radio: RadioComposition,
    cleanup: ResourceCleanup,
) -> tuple[SystemPerformanceMonitor, DiagnosticsScreen, PerformanceStatusPresenter]:
    """Wire runtime measurements and register their cleanup during assembly."""
    performance = SystemPerformanceMonitor(
        cesium_diagnostics=lambda: navigation_maps.render_diagnostics,
    )
    cleanup.callback(performance.close)
    diagnostics = DiagnosticsScreen(
        app,
        provider=performance,
        history=performance.history,
        theme_bundle=lambda: theme_bundle(app.theme_mode),
        on_back=app.close_diagnostics,
        sdrforge_diagnostics=(
            radio.rigctl_client.connection_diagnostics if radio.rigctl_client is not None else None
        ),
    )
    performance_status = PerformanceStatusPresenter(
        app, performance, app.set_performance_status, on_sample=app.update_performance_overlay
    )
    cleanup.callback(performance_status.close)
    return performance, diagnostics, performance_status
