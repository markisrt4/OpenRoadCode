# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Built-in orcUi screen constructors."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from apps.orcUi.trip_presenter import TripPresentationState
from apps.orcUi.vehicle_presenter import VehiclePresentationState
from common.units import UnitSystem
from ui.automotive.automotive_telemetry_profile import AutomotiveTelemetryProfile
from ui.automotive.engine_analysis import EngineAnalysis
from ui.automotive.vehicle_configuration import VehicleConfiguration
from ui.navigation import (
    MapRequestHandlerIf,
    RouteRequestHandlerIf,
    RouteSimulationRequestHandlerIf,
)
from ui.navigation.host_location_ui_if import HostLocationRequestHandlerIf, HostLocationState
from ui.navigation.map_platform_if import MapPlatformControlIf
from ui.navigation.navigation_experience_if import NavigationExperienceRequestHandlerIf
from ui.navigation.saved_places_settings_if import SavedPlacesSettingsRequestHandlerIf
from ui.navigation.navigation_places_request_handler_if import NavigationPlacesRequestHandlerIf
from ui.navigation.waze_request_handler_if import WazeRequestHandlerIf
from ui.radio.radio_visualization_config import RadioVisualizationSettingsIf
from ui.radio.receiver_settings_if import ReceiverSettingsIf
from ui.radio.rf_hardware_config_if import RfHardwareConfigIf
from ui.system.audio_settings_if import AudioSettingsIf
from ui.system.online_mode_if import OnlineModeIf
from ui.theme import ThemeBundle
from ui.tooltip_if import TooltipFactoryIf
from ui.weather.radar_ui_if import RadarPalette

from .navigation_panel import NavigationPanel
from .settings_panel import SettingsPanel
from .shell_content import panel
from .vehicle_panel import VehiclePanel


def build_navigation_screen(
    parent: tk.Misc,
    *,
    map_request_handler: MapRequestHandlerIf,
    places_handler: NavigationPlacesRequestHandlerIf,
    drawer_handler,
    route_request_handler: RouteRequestHandlerIf,
    route_simulation_handler: RouteSimulationRequestHandlerIf,
    on_back: Callable[[], None],
    theme: ThemeBundle,
    online_mode: OnlineModeIf | None = None,
    tooltip_factory: TooltipFactoryIf | None = None,
    map_platform: MapPlatformControlIf | None = None,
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
) -> NavigationPanel:
    screen = NavigationPanel(
        parent,
        map_request_handler=map_request_handler,
        places_handler=places_handler,
        drawer_handler=drawer_handler,
        route_request_handler=route_request_handler,
        route_simulation_handler=route_simulation_handler,
        on_back=on_back,
        theme_bundle=theme,
        online_mode=online_mode,
        tooltip_factory=tooltip_factory,
        map_platform=map_platform,
        waze_handler=waze_handler,
        experience_handler=experience_handler,
        radar_enabled=radar_enabled,
        radar_frame_time=radar_frame_time,
        radar_palette=radar_palette,
        on_radar_palette_changed=on_radar_palette_changed,
        on_radar_toggle=on_radar_toggle,
        on_radar_previous=on_radar_previous,
        on_radar_next=on_radar_next,
        on_radar_live=on_radar_live,
        on_radar_play=on_radar_play,
        on_radar_seek=on_radar_seek,
        on_radar_speed=on_radar_speed,
        on_radar_source=on_radar_source,
    )
    screen.pack(fill=tk.BOTH, expand=True)
    return screen


def build_vehicle_screen(
    parent: tk.Misc,
    *,
    on_back: Callable[[], None],
    on_view_changed: Callable[[str], None] | None = None,
    on_telemetry_profile: Callable[[AutomotiveTelemetryProfile], None] | None,
    state: VehiclePresentationState,
    trip_state: TripPresentationState,
    theme: ThemeBundle,
    vehicle_configuration: VehicleConfiguration,
    engine_analysis: EngineAnalysis,
) -> VehiclePanel:
    screen = VehiclePanel(
        parent,
        on_back=on_back,
        on_view_changed=on_view_changed,
        on_telemetry_profile=on_telemetry_profile,
        state=state,
        trip_state=trip_state,
        theme_bundle=theme,
        vehicle_configuration=vehicle_configuration,
        engine_analysis=engine_analysis,
    )
    screen.pack(fill=tk.BOTH, expand=True)
    return screen


def build_settings_screen(
    parent: tk.Misc,
    *,
    vehicle_configuration: VehicleConfiguration,
    on_vehicle_configuration_changed: Callable[[VehicleConfiguration], None],
    unit_system: UnitSystem,
    on_unit_system_changed: Callable[[UnitSystem], None],
    on_back: Callable[[], None],
    theme: ThemeBundle,
    host_location_handler: HostLocationRequestHandlerIf | None = None,
    host_location_state: HostLocationState | None = None,
    saved_places: SavedPlacesSettingsRequestHandlerIf | None = None,
    rf_hardware_config: RfHardwareConfigIf | None = None,
    rf_visualization_settings: RadioVisualizationSettingsIf | None = None,
    receiver_settings: ReceiverSettingsIf | None = None,
    audio_settings: AudioSettingsIf | None = None,
    performance_overlay_enabled: Callable[[], bool] | None = None,
    on_performance_overlay_changed: Callable[[bool], None] | None = None,
    configure_spotify: Callable[[], None] | None = None,
) -> SettingsPanel:
    screen = SettingsPanel(
        parent,
        vehicle_configuration=vehicle_configuration,
        on_vehicle_configuration_changed=on_vehicle_configuration_changed,
        unit_system=unit_system,
        on_unit_system_changed=on_unit_system_changed,
        on_back=on_back,
        theme_bundle=theme,
        host_location_handler=host_location_handler,
        host_location_state=host_location_state,
        saved_places=saved_places,
        rf_hardware_config=rf_hardware_config,
        rf_visualization_settings=rf_visualization_settings,
        receiver_settings=receiver_settings,
        audio_settings=audio_settings,
        performance_overlay_enabled=performance_overlay_enabled,
        on_performance_overlay_changed=on_performance_overlay_changed,
        configure_spotify=configure_spotify,
    )
    screen.pack(fill=tk.BOTH, expand=True)
    return screen


def build_placeholder(parent: tk.Misc, name: str, *, theme: ThemeBundle) -> None:
    ui = theme.ui
    frame = panel(parent, name, ui.accent_success, theme=theme)
    frame.pack(fill=tk.BOTH, expand=True)
    tk.Label(
        frame,
        text=f"{name}\nCOMING NEXT",
        fg=ui.text,
        bg=ui.surface,
        font=("Sans", 24, "bold"),
    ).place(relx=0.5, rely=0.5, anchor="center")
