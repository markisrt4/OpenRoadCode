# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Compose the ORC shell with map, volume, and state-ingress infrastructure."""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from dataclasses import dataclass, field

from apps.orcUi.composition.window_title import application_name
from apps.orcUi.core_runtime import MapRuntime, StateIngressRuntime
from apps.orcUi.earthforge_command_publisher import EarthForgeCommandPublisher
from apps.orcUi.earthforge_map_runtime import EarthForgeMapRuntime
from apps.orcUi.frontend.tk.orc_ui_app import OrcUiApp
from apps.orcUi.frontend.tk.presentation_state import OrcUiPresentationState
from apps.orcUi.vehicle_configuration_state import VehicleConfigurationState
from common.navigation_data import navigation_data_root
from common.resource_cleanup import ResourceCleanup, close_resources
from common.xdg_paths import openroadcode_state_dir
from config.runtime_config import RuntimeConfigParser
from config.service_runtime_config import ServiceRuntimeConfigParser
from controllers.audio import PipewireAudioController, SystemVolumeHandler
from controllers.automotive import AutomotiveTelemetryProfile, TripTracker
from controllers.automotive.fuel_model import FuelModel
from controllers.automotive.vehicle_settings_store import VehicleSettingsStore
from controllers.cache import PersistentCache
from controllers.connectivity.online_mode import OnlineModeController
from controllers.connectivity.shell_connectivity_controller import ShellConnectivityController
from controllers.map_renderer.map_camera_runtime import MapCameraRuntime
from controllers.navigation.navigation_route_request_handler import (
    NavigationRouteRequestHandler,
)
from controllers.system import SystemLifecycleController
from hardware_io.buttons.push_button_if import PushButtonIf
from messaging.contracts.automotive import AutomotiveTelemetryProfileRequestPublisher
from messaging.zeromq import ZeroMqPublisher, ZeroMqSubscriber
from messaging.zeromq.endpoints import LOCAL_PUBLISHER_ENDPOINT, LOCAL_SUBSCRIBER_ENDPOINT
from protocols.map_renderer.map_renderer_client import MapRendererClient
from services.automotive.automotive_service_cli import DEFAULT_RUNTIME_CONFIG
from services.navigation.navigation_command_client import NavigationCommandClient
from services.trip import TripRuntime
from ui.navigation.map_runtime_if import MapRuntimeIf
from ui.theme import ThemeMode

from .power_button import create_power_button
from .rotary_input import RotaryInput, create_rotary_input


@dataclass(slots=True)
class CoreComposition:
    """! @brief Own the shell-facing infrastructure for one ORC UI process."""

    app: OrcUiApp
    presentation: OrcUiPresentationState
    vehicle_configuration: VehicleConfigurationState
    map_runtime: MapRuntimeIf
    map_camera: MapCameraRuntime
    route_request_handler: NavigationRouteRequestHandler
    telemetry_profile_request: Callable[[AutomotiveTelemetryProfile], None]
    state_ingress: StateIngressRuntime
    trip_runtime: TripRuntime
    trip_publisher: ZeroMqPublisher
    telemetry_profile_publisher: ZeroMqPublisher
    lifecycle: SystemLifecycleController
    volume: SystemVolumeHandler | None
    connectivity: ShellConnectivityController | None = None
    power_button: PushButtonIf | None = None
    rotary_input: RotaryInput | None = None

    earthforge_publisher: EarthForgeCommandPublisher | None = None
    _closed: bool = field(default=False, init=False)

    def start(self) -> None:
        """! @brief Start connectivity and state ingress and refresh the restored volume setting.
        @param self Instance of CoreComposition.
        """
        if self.connectivity is not None:
            self.connectivity.start()
        if self.volume is not None:
            self.volume.refresh(restore_cached=True)
        self.map_camera.start()
        self.state_ingress.start()
        self.trip_runtime.start()
        if self.power_button is not None:
            self.power_button.start()
        if self.rotary_input is not None:
            self.rotary_input.start()

    def close(self) -> None:
        """! @brief Shut down owned services once, including map rendering and location ingress.
        @param self Instance of CoreComposition.
        """
        if self._closed:
            return
        self._closed = True
        close_resources(
            *([self.rotary_input.close] if self.rotary_input is not None else []),
            *([self.power_button.stop] if self.power_button is not None else []),
            self.map_runtime.stop,
            self.app.shutdown,
            *([self.connectivity.close] if self.connectivity is not None else []),
            self.trip_runtime.close,
            self.state_ingress.close,
            self.trip_publisher.close,
            self.telemetry_profile_publisher.close,
            self.route_request_handler.close,
            self.map_camera.close,
            *([self.earthforge_publisher.close] if self.earthforge_publisher is not None else []),
        )


def create_core_composition() -> CoreComposition:
    """! @brief Create the selected frontend shell and inject runtime-facing dependencies.
    @return Core shell and its shared map and state-ingress runtime.
    """
    with ResourceCleanup() as cleanup:
        backend = os.environ.get("ORC_MAP_BACKEND", "legacy")
        if backend not in {"legacy", "earthforge"}:
            raise ValueError(f"Unsupported ORC_MAP_BACKEND: {backend}")
        publisher = EarthForgeCommandPublisher() if backend == "earthforge" else None
        if publisher is not None:
            cleanup.callback(publisher.close)
        map_runtime: MapRuntimeIf
        if publisher is None:
            map_runtime = MapRuntime()
            cleanup.callback(map_runtime.stop)
        map_camera = MapCameraRuntime(
            **(
                {"renderer_client": MapRendererClient(publisher=publisher)}
                if publisher is not None
                else {}
            ),
            zoom_level=16.5,
            pitch_rad=math.radians(45.0),
            follow_enabled=True,
        )
        cleanup.callback(map_camera.close)
        route_request_handler = NavigationRouteRequestHandler(NavigationCommandClient())
        cleanup.callback(route_request_handler.close)
        lifecycle = SystemLifecycleController()
        presentation = OrcUiPresentationState()
        runtime_config = ServiceRuntimeConfigParser(DEFAULT_RUNTIME_CONFIG).load()
        rotary_override = os.environ.get("ORC_ROTARY_ENCODERS")
        rotary_config = (
            None
            if rotary_override
            else RuntimeConfigParser(
                os.environ.get("OPENROADCODE_RUNTIME_CONFIG") or DEFAULT_RUNTIME_CONFIG
            )
            .load_input()
            .rotary_encoders
        )
        vehicle_settings = VehicleSettingsStore(default=runtime_config.vehicle)
        vehicle_configuration = VehicleConfigurationState(
            vehicle_settings.load(),
            save=vehicle_settings.save,
        )
        telemetry_profile_publisher = ZeroMqPublisher(LOCAL_PUBLISHER_ENDPOINT)
        cleanup.callback(telemetry_profile_publisher.close)
        telemetry_profile_requests = AutomotiveTelemetryProfileRequestPublisher(
            telemetry_profile_publisher,
            source="orc-ui",
        )
        telemetry_profile_request = telemetry_profile_requests.publish
        app = OrcUiApp(
            lifecycle_handler=lifecycle,
            online_mode=OnlineModeController(),
            application_name=application_name(),
        )
        cleanup.callback(app.shutdown)
        if publisher is not None:
            position = map_camera.current_position
            initial_view = (
                math.degrees(position.longitude_rad) if position is not None else 0.0,
                math.degrees(position.latitude_rad) if position is not None else 0.0,
                16.5,
            )

            def schedule(delay: int, callback: Callable[[], None]) -> str:
                token = app.schedule_ui_callback(delay, callback)
                if not isinstance(token, str):
                    raise RuntimeError("ORC UI scheduler unavailable")
                return token

            map_runtime = EarthForgeMapRuntime(
                publisher,
                map_pack=str(navigation_data_root()),
                initial_view=initial_view,
                replay=map_camera.request_replay_map_presentation,
                after=schedule,
                after_cancel=app.cancel_ui_callback,
            )
            cleanup.callback(map_runtime.stop)
        map_runtime.set_theme(ThemeMode.DARK)
        power_button = create_power_button(
            os.environ.get("ORC_POWER_BUTTON_PIN"),
            app.dispatch_ui,
            app.show_power_dialog,
        )
        if power_button is not None:
            cleanup.callback(power_button.stop)
        connectivity = ShellConnectivityController(
            app.online_mode, app, app.set_online_status, app.set_screen_status
        )
        cleanup.callback(connectivity.close)
        app.set_connectivity_handler(connectivity.toggle)
        volume = None
        if os.environ.get("ORC_NO_AUDIO") != "1":
            volume = SystemVolumeHandler(
                audio_controller=PipewireAudioController(),
                volume_ui=app,
                cache=PersistentCache(openroadcode_state_dir("audio")),
                set_status=app.set_screen_status,
            )
            app.set_volume_request_handler(volume)
        state_ingress = StateIngressRuntime(
            schedule_ui=app.schedule_ui_callback,
            apply_vehicle_state=presentation.apply_vehicle,
            apply_engine_analysis=presentation.apply_engine_analysis,
            apply_trip_state=presentation.apply_trip,
            apply_position_state=presentation.apply_position,
            apply_attitude_state=presentation.apply_attitude,
            apply_route_guidance_state=presentation.apply_route_guidance,
            apply_weather_alert=presentation.apply_weather_alert,
            vehicle_configuration=vehicle_configuration.configuration,
        )
        cleanup.callback(state_ingress.close)
        vehicle_configuration.observe(state_ingress.set_vehicle_configuration)
        fuel_config = runtime_config.automotive.fuel
        trip_tracker = TripTracker(
            fuel_model=FuelModel(
                engine_displacement_m3=fuel_config.engine_displacement_l / 1000.0,
                volumetric_efficiency=fuel_config.volumetric_efficiency,
            )
        )
        trip_publisher = ZeroMqPublisher(LOCAL_PUBLISHER_ENDPOINT)
        cleanup.callback(trip_publisher.close)
        with ResourceCleanup() as acquired:
            trip_subscriber = ZeroMqSubscriber(LOCAL_SUBSCRIBER_ENDPOINT)
            acquired.callback(trip_subscriber.close)
            trip_runtime = TripRuntime(
                trip_subscriber,
                trip_publisher,
                tracker=trip_tracker,
                publish_source="orc-ui-trip-runtime",
            )
            cleanup.callback(trip_runtime.close)
            acquired.release()
        composition = CoreComposition(
            app=app,
            presentation=presentation,
            vehicle_configuration=vehicle_configuration,
            map_runtime=map_runtime,
            earthforge_publisher=publisher,
            map_camera=map_camera,
            route_request_handler=route_request_handler,
            telemetry_profile_request=telemetry_profile_request,
            state_ingress=state_ingress,
            trip_runtime=trip_runtime,
            trip_publisher=trip_publisher,
            telemetry_profile_publisher=telemetry_profile_publisher,
            lifecycle=lifecycle,
            volume=volume,
            connectivity=connectivity,
            power_button=power_button,
            rotary_input=create_rotary_input(
                rotary_override,
                app.dispatch_ui,
                app.handle_screen_action,
                volume,
                config=rotary_config,
            ),
        )
        cleanup.release()
        return composition
