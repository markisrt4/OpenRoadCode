# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Tests for runtime adapters injected into the ORC Tk shell."""

import unittest
from unittest.mock import Mock, patch

from apps.orcUi.core_runtime import MapRuntime, StateIngressRuntime
from apps.orcUi.orc_theme import ThemeMode


class MapRuntimeTest(unittest.TestCase):
    """! @brief Exercise map runtime with isolated dependencies."""

    @patch("apps.orcUi.core_runtime.install_map_style")
    def test_set_theme_installs_map_style(self, install_map_style: Mock) -> None:
        """! @brief Verify that set theme installs map style.
        @param self Instance of MapRuntimeTest.
        @param install_map_style Patched install map style dependency supplied by the test.
        """
        runtime = MapRuntime(Mock())

        runtime.set_theme(ThemeMode.LIGHT)

        install_map_style.assert_called_once_with(ThemeMode.LIGHT)

    @patch.dict("apps.orcUi.core_runtime.os.environ", {"DISPLAY": ":9"})
    def test_launch_supplies_display_and_parent_window(self) -> None:
        """! @brief Verify that launch supplies display and parent window.
        @param self Instance of MapRuntimeTest.
        """
        renderer = Mock()
        runtime = MapRuntime(renderer)

        runtime.launch(1234)

        renderer.launch.assert_called_once_with(display=":9", parent_window_id=1234)

    @patch("apps.orcUi.core_runtime.install_map_style")
    @patch.dict("apps.orcUi.core_runtime.os.environ", {"DISPLAY": ":1"})
    def test_set_theme_restarts_running_renderer(self, install_map_style: Mock) -> None:
        """! @brief Verify that set theme restarts running renderer.
        @param self Instance of MapRuntimeTest.
        @param install_map_style Patched install map style dependency supplied by the test.
        """
        renderer = Mock()
        renderer.is_running.return_value = True
        runtime = MapRuntime(renderer)
        runtime.launch(1234)
        runtime.set_theme(ThemeMode.DARK)
        renderer.reset_mock()
        install_map_style.reset_mock()
        renderer.is_running.return_value = True

        runtime.set_theme(ThemeMode.LIGHT)

        install_map_style.assert_called_once_with(ThemeMode.LIGHT)
        renderer.stop.assert_called_once_with()
        renderer.launch.assert_called_once_with(display=":1", parent_window_id=1234)

    @patch("apps.orcUi.core_runtime.install_map_style")
    def test_same_theme_does_not_restart_renderer(self, install_map_style: Mock) -> None:
        """! @brief Verify that same theme does not restart renderer.
        @param self Instance of MapRuntimeTest.
        @param install_map_style Patched install map style dependency supplied by the test.
        """
        renderer = Mock()
        renderer.is_running.return_value = True
        runtime = MapRuntime(renderer)
        runtime.launch(1234)
        runtime.set_theme(ThemeMode.DARK)
        renderer.reset_mock()
        renderer.is_running.return_value = True

        runtime.set_theme(ThemeMode.DARK)

        install_map_style.assert_called_with(ThemeMode.DARK)
        renderer.stop.assert_not_called()
        renderer.launch.assert_not_called()

    @patch("apps.orcUi.core_runtime.install_map_style")
    def test_theme_after_stop_does_not_restart_obsolete_host(self, install_map_style):
        """! @brief Verify that theme after stop does not restart obsolete host.
        @param self Instance of MapRuntimeTest.
        @param install_map_style Patched install map style dependency supplied by the test.
        """
        renderer = Mock()
        runtime = MapRuntime(renderer)
        runtime.launch(1234)
        runtime.stop()
        renderer.reset_mock()
        renderer.is_running.return_value = True
        runtime.set_theme(ThemeMode.LIGHT)
        renderer.launch.assert_not_called()
        renderer.stop.assert_not_called()

    @patch.dict("apps.orcUi.core_runtime.os.environ", {"DISPLAY": ":1"})
    def test_launch_replaces_running_renderer_for_new_host(self):
        """! @brief Verify that launch replaces running renderer for new host.
        @param self Instance of MapRuntimeTest.
        """
        renderer = Mock()
        renderer.is_running.return_value = True
        runtime = MapRuntime(renderer)
        runtime.launch(1234)
        renderer.reset_mock()
        runtime.launch(5678)
        renderer.stop.assert_called_once()
        renderer.launch.assert_called_once_with(display=":1", parent_window_id=5678)

    def test_stop_delegates_to_renderer(self) -> None:
        """! @brief Verify that stop delegates to renderer.
        @param self Instance of MapRuntimeTest.
        """
        renderer = Mock()
        runtime = MapRuntime(renderer)

        runtime.stop()

        renderer.stop.assert_called_once_with()


class StateIngressRuntimeTest(unittest.TestCase):
    """! @brief Exercise state ingress runtime with isolated dependencies."""

    def setUp(self) -> None:
        """! @brief Initialize fresh test dependencies before each case.
        @param self Instance of StateIngressRuntimeTest.
        """
        self.schedule_ui = Mock()
        self.vehicle_sink = Mock()
        self.analysis_sink = Mock()
        self.trip_sink = Mock()
        self.position_sink = Mock()
        self.attitude_sink = Mock()
        self.guidance_sink = Mock()
        self.dispatcher = Mock()
        self.runtime = StateIngressRuntime(
            schedule_ui=self.schedule_ui,
            apply_vehicle_state=self.vehicle_sink,
            apply_engine_analysis=self.analysis_sink,
            apply_trip_state=self.trip_sink,
            apply_position_state=self.position_sink,
            apply_attitude_state=self.attitude_sink,
            apply_route_guidance_state=self.guidance_sink,
            dispatcher=self.dispatcher,
        )

    def test_start_schedules_ui_drain_before_dispatcher(self) -> None:
        """! @brief Verify that start schedules UI drain before dispatcher.
        @param self Instance of StateIngressRuntimeTest.
        """
        self.runtime.start()

        self.schedule_ui.assert_called_once_with(0, self.runtime._drain_ui_queue)
        self.dispatcher.start.assert_called_once_with()

    def test_lifecycle_delegates_to_dispatcher(self) -> None:
        """! @brief Verify that lifecycle delegates to dispatcher.
        @param self Instance of StateIngressRuntimeTest.
        """
        self.runtime.start()
        self.runtime.close()

        self.dispatcher.start.assert_called_once_with()
        self.dispatcher.close.assert_called_once_with()

    def test_close_drops_late_ui_delivery(self) -> None:
        """! @brief Verify that close drops late UI delivery.
        @param self Instance of StateIngressRuntimeTest.
        """
        self.runtime.close()

        self.runtime._schedule_state(self.vehicle_sink)
        self.runtime._drain_ui_queue()

        self.vehicle_sink.assert_not_called()

    def test_worker_state_enqueue_does_not_call_tk_scheduler(self) -> None:
        """! @brief Verify that worker state enqueue does not call Tk scheduler.
        @param self Instance of StateIngressRuntimeTest.
        """
        self.runtime._schedule_state(self.vehicle_sink)

        self.schedule_ui.assert_not_called()
        self.vehicle_sink.assert_not_called()

    def test_ui_drain_applies_queued_state_and_reschedules(self) -> None:
        """! @brief Verify that UI drain applies queued state and reschedules.
        @param self Instance of StateIngressRuntimeTest.
        """
        self.runtime._schedule_state(self.vehicle_sink)

        self.runtime._drain_ui_queue()

        self.vehicle_sink.assert_called_once_with()
        self.schedule_ui.assert_called_once_with(
            self.runtime._UI_DRAIN_INTERVAL_MS,
            self.runtime._drain_ui_queue,
        )

    @patch("apps.orcUi.core_runtime.EngineAnalyzer.analyze")
    @patch("apps.orcUi.core_runtime.VehiclePresenter.present")
    def test_vehicle_message_is_presented_before_ui_drain(
        self,
        present: Mock,
        analyze: Mock,
    ) -> None:
        """! @brief Verify that vehicle message is presented before UI drain.
        @param self Instance of StateIngressRuntimeTest.
        @param present Patched present dependency supplied by the test.
        @param analyze Patched analyze dependency supplied by the test.
        """
        message = Mock()
        state = present.return_value
        analysis = analyze.return_value

        self.runtime._on_vehicle_message(message)

        present.assert_called_once_with(message.data)
        analyze.assert_called_once_with(message.data)
        self.schedule_ui.assert_not_called()
        self.vehicle_sink.assert_not_called()
        self.analysis_sink.assert_not_called()
        self.runtime._drain_ui_queue()
        self.vehicle_sink.assert_called_once_with(state)
        self.analysis_sink.assert_called_once_with(analysis)

    @patch("apps.orcUi.core_runtime.TripPresenter.present")
    def test_trip_message_is_presented_before_ui_drain(self, present: Mock) -> None:
        """! @brief Verify that trip message is presented before UI drain.
        @param self Instance of StateIngressRuntimeTest.
        @param present Patched present dependency supplied by the test.
        """
        message = Mock()
        state = present.return_value

        self.runtime._on_trip_message(message)

        present.assert_called_once_with(message.data)
        self.schedule_ui.assert_not_called()
        self.trip_sink.assert_not_called()
        self.runtime._drain_ui_queue()
        self.trip_sink.assert_called_once_with(state)

    @patch("apps.orcUi.core_runtime.NavigationPresenter.present_position")
    def test_position_message_is_presented_before_ui_drain(self, present: Mock) -> None:
        """! @brief Verify that position message is presented before UI drain.
        @param self Instance of StateIngressRuntimeTest.
        @param present Patched present dependency supplied by the test.
        """
        message = Mock()
        state = present.return_value

        self.runtime._on_position_message(message)

        self.schedule_ui.assert_not_called()
        self.runtime._drain_ui_queue()
        self.position_sink.assert_called_once_with(state)

    def test_route_guidance_message_is_forwarded_on_ui_drain(self) -> None:
        """! @brief Verify that route guidance message is forwarded on UI drain.
        @param self Instance of StateIngressRuntimeTest.
        """
        message = Mock()
        self.runtime._on_route_guidance_message(message)
        self.schedule_ui.assert_not_called()
        self.runtime._drain_ui_queue()
        self.guidance_sink.assert_called_once_with(message)

    @patch("apps.orcUi.core_runtime.NavigationPresenter.present_attitude")
    def test_attitude_message_is_presented_before_ui_drain(self, present: Mock) -> None:
        """! @brief Verify that attitude message is presented before UI drain.
        @param self Instance of StateIngressRuntimeTest.
        @param present Patched present dependency supplied by the test.
        """
        message = Mock()
        state = present.return_value

        self.runtime._on_attitude_message(message)

        self.schedule_ui.assert_not_called()
        self.runtime._drain_ui_queue()
        self.attitude_sink.assert_called_once_with(state)


if __name__ == "__main__":
    unittest.main()
