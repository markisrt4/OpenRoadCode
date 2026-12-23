# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Tests for shell/map/volume/state-ingress composition."""

import math
import unittest
from unittest.mock import ANY, Mock, patch

from apps.orcUi.composition.core import CoreComposition, create_core_composition
from apps.orcUi.frontend.tk.presentation_state import OrcUiPresentationState
from apps.orcUi.vehicle_configuration_state import VehicleConfigurationState
from controllers.automotive import VehicleConfiguration


class CoreCompositionTest(unittest.TestCase):
    """! @brief Exercise core composition with isolated dependencies."""

    def test_lifecycle_refreshes_volume_starts_ingress_and_closes_map(self) -> None:
        """! @brief Verify that lifecycle refreshes volume starts ingress and closes map.
        @param self Instance of CoreCompositionTest.
        """
        app = Mock()
        presentation = Mock(spec=OrcUiPresentationState)
        vehicle_configuration = VehicleConfigurationState(VehicleConfiguration())
        map_runtime = Mock()
        map_camera = Mock()
        route_handler = Mock()
        telemetry_profile_request = Mock()
        ingress = Mock()
        trip_runtime = Mock()
        trip_publisher = Mock()
        telemetry_profile_publisher = Mock()
        lifecycle = Mock()
        volume = Mock()
        core = CoreComposition(
            app=app,
            presentation=presentation,
            vehicle_configuration=vehicle_configuration,
            map_runtime=map_runtime,
            map_camera=map_camera,
            route_request_handler=route_handler,
            telemetry_profile_request=telemetry_profile_request,
            state_ingress=ingress,
            trip_runtime=trip_runtime,
            trip_publisher=trip_publisher,
            telemetry_profile_publisher=telemetry_profile_publisher,
            lifecycle=lifecycle,
            volume=volume,
        )

        core.start()
        core.close()

        volume.refresh.assert_called_once_with(restore_cached=True)
        map_camera.start.assert_called_once_with()
        ingress.start.assert_called_once_with()
        trip_runtime.start.assert_called_once_with()
        trip_runtime.close.assert_called_once_with()
        ingress.close.assert_called_once_with()
        trip_publisher.close.assert_called_once_with()
        telemetry_profile_publisher.close.assert_called_once_with()
        route_handler.close.assert_called_once_with()
        map_camera.close.assert_called_once_with()
        map_runtime.stop.assert_called_once_with()

    @patch.dict("os.environ", {"ORC_MAP_BACKEND": "legacy"})
    @patch("apps.orcUi.composition.core.ZeroMqSubscriber")
    @patch("apps.orcUi.composition.core.ZeroMqPublisher")
    @patch("apps.orcUi.composition.core.TripRuntime")
    @patch("apps.orcUi.composition.core.PipewireAudioController")
    @patch("apps.orcUi.composition.core.SystemVolumeHandler")
    @patch("apps.orcUi.composition.core.SystemLifecycleController")
    @patch("apps.orcUi.composition.core.StateIngressRuntime")
    @patch("apps.orcUi.composition.core.NavigationRouteRequestHandler")
    @patch("apps.orcUi.composition.core.NavigationCommandClient")
    @patch("apps.orcUi.composition.core.OrcUiApp")
    @patch("apps.orcUi.composition.core.MapCameraRuntime")
    @patch("apps.orcUi.composition.core.MapRuntime")
    def test_factory_injects_shell_runtime_dependencies_and_ui_state_sinks(
        self,
        map_runtime_type: Mock,
        map_camera_type: Mock,
        app_type: Mock,
        command_client_type: Mock,
        route_handler_type: Mock,
        ingress_type: Mock,
        lifecycle_type: Mock,
        volume_type: Mock,
        audio_type: Mock,
        trip_runtime_type: Mock,
        publisher_type: Mock,
        subscriber_type: Mock,
    ) -> None:
        """! @brief Verify that factory injects shell runtime dependencies and UI state sinks.
        @param self Instance of CoreCompositionTest.
        @param map_runtime_type Patched map runtime dependency supplied by the test.
        @param map_camera_type Patched map camera dependency supplied by the test.
        @param app_type Patched app dependency supplied by the test.
        @param command_client_type Patched command client dependency supplied by the test.
        @param route_handler_type Patched route handler dependency supplied by the test.
        @param ingress_type Patched ingress dependency supplied by the test.
        @param lifecycle_type Patched lifecycle dependency supplied by the test.
        @param volume_type Patched volume dependency supplied by the test.
        @param audio_type Patched audio dependency supplied by the test.
        @param trip_runtime_type Patched trip runtime dependency supplied by the test.
        @param publisher_type Patched publisher dependency supplied by the test.
        @param subscriber_type Patched subscriber dependency supplied by the test.
        """
        map_runtime = map_runtime_type.return_value
        map_camera = map_camera_type.return_value
        lifecycle = lifecycle_type.return_value
        audio = audio_type.return_value
        volume = volume_type.return_value
        app = app_type.return_value
        command_client = command_client_type.return_value
        route_handler = route_handler_type.return_value

        core = create_core_composition()

        map_camera_type.assert_called_once_with(
            zoom_level=16.5,
            pitch_rad=math.radians(45.0),
            follow_enabled=True,
        )
        command_client_type.assert_called_once_with()
        route_handler_type.assert_called_once_with(command_client)
        app_type.assert_called_once()
        app_kwargs = app_type.call_args.kwargs
        self.assertIs(app_kwargs["lifecycle_handler"], lifecycle)
        map_runtime.set_theme.assert_called_once()
        self.assertIsInstance(core.presentation, OrcUiPresentationState)
        self.assertIsInstance(core.vehicle_configuration, VehicleConfigurationState)
        self.assertTrue(callable(core.telemetry_profile_request))
        volume_type.assert_called_once_with(
            audio_controller=audio,
            volume_ui=app,
            set_status=app.set_screen_status,
            cache=ANY,
        )
        app.set_volume_request_handler.assert_called_once_with(volume)
        ingress_type.assert_called_once()
        ingress_kwargs = ingress_type.call_args.kwargs
        self.assertIs(ingress_kwargs["schedule_ui"], app.schedule_ui_callback)
        self.assertIs(ingress_kwargs["apply_vehicle_state"].__self__, core.presentation)
        self.assertIs(ingress_kwargs["apply_engine_analysis"].__self__, core.presentation)
        self.assertIs(ingress_kwargs["apply_trip_state"].__self__, core.presentation)
        self.assertIs(ingress_kwargs["apply_position_state"].__self__, core.presentation)
        self.assertIs(ingress_kwargs["apply_attitude_state"].__self__, core.presentation)
        self.assertIs(ingress_kwargs["apply_route_guidance_state"].__self__, core.presentation)
        self.assertIs(ingress_kwargs["apply_weather_alert"].__self__, core.presentation)
        self.assertIsNotNone(ingress_kwargs["vehicle_configuration"])
        self.assertIs(core.app, app)
        self.assertIs(core.map_runtime, map_runtime)
        self.assertIs(core.map_camera, map_camera)
        self.assertIs(core.route_request_handler, route_handler)
        self.assertIs(core.state_ingress, ingress_type.return_value)
        self.assertIs(core.trip_runtime, trip_runtime_type.return_value)
        self.assertIs(core.trip_publisher, publisher_type.return_value)
        self.assertIs(core.lifecycle, lifecycle)
        self.assertIs(core.volume, volume)


if __name__ == "__main__":
    unittest.main()
