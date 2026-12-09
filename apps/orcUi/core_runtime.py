# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Runtime adapters used by the ORC Tk shell.

The shell consumes these semantic adapters instead of constructing process,
ZeroMQ, decoder, or presenter infrastructure itself.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from queue import Empty, SimpleQueue

from apps.launchers.map_renderer_launcher import MapRendererLauncher
from apps.orcUi.map_theme_runtime import install_map_style
from apps.orcUi.navigation_presenter import (
    AttitudePresentationState,
    NavigationPresenter,
    PositionPresentationState,
)
from apps.orcUi.trip_presenter import TripPresentationState, TripPresenter
from apps.orcUi.vehicle_presenter import VehiclePresentationState, VehiclePresenter
from apps.orcUi.weather_alert_presenter import WeatherAlertPresentationState, WeatherAlertPresenter
from controllers.automotive import EngineAnalysis, EngineAnalyzer, VehicleConfiguration
from messaging.contracts.automotive import (
    TRIP_STATE_TOPIC,
    VEHICLE_STATE_TOPIC,
    decode_trip_state,
    decode_vehicle_state,
)
from messaging.contracts.navigation import (
    ATTITUDE_STATE_TOPIC,
    POSITION_STATE_TOPIC,
    decode_attitude_state,
    decode_position_state,
)
from messaging.contracts.route_guidance import (
    ROUTE_GUIDANCE_STATE_TOPIC,
    RouteGuidanceStateMessage,
    decode_route_guidance_state,
)
from messaging.contracts.weather import WEATHER_ALERT_TOPIC, decode_weather_alert
from messaging.message_dispatcher import MessageDispatcher
from messaging.zeromq import ZeroMqSubscriber
from messaging.zeromq.endpoints import LOCAL_SUBSCRIBER_ENDPOINT
from ui.theme import ThemeMode


class MapRuntime:
    """! @brief Own the external map-renderer process, style, and X11 launch details."""

    def __init__(self, renderer: MapRendererLauncher | None = None) -> None:
        """! @brief Select the native renderer and the process X11 display.
        @param self Instance of MapRuntime.
        @param renderer Renderer launcher used by the owned map runtime.
        """
        self._renderer = renderer or MapRendererLauncher()
        self._display = os.environ.get("DISPLAY", ":1")
        self._parent_window_id: int | None = None
        self._theme_mode: ThemeMode | None = None

    @property
    def state(self):
        """! @brief Expose the native renderer state.
        @param self Instance of MapRuntime.
        """
        return self._renderer.state

    def set_theme(self, mode: ThemeMode) -> None:
        """! @brief Install map presentation assets for the requested ORC theme.
        @param self Instance of MapRuntime.
        @param mode Requested theme mode.
        """
        install_map_style(mode)
        if mode is self._theme_mode:
            return
        self._theme_mode = mode
        if self._parent_window_id is not None and self._renderer.is_running():
            self._renderer.stop()
            self._renderer.launch(
                display=self._display,
                parent_window_id=self._parent_window_id,
            )

    def launch(self, parent_window_id: int) -> None:
        """! @brief Launch or reparent the native renderer unless platform policy disables it.
        @param self Instance of MapRuntime.
        @param parent_window_id Native window identifier of the embedding parent.
        """
        if os.environ.get("ORC_NO_NATIVE_MAP") == "1" or os.environ.get("ORC_NO_OPENGL") == "1":
            return
        if (
            self._parent_window_id is not None
            and self._parent_window_id != parent_window_id
            and self._renderer.is_running()
        ):
            self._renderer.stop()
        self._display = os.environ.get("DISPLAY", ":1")
        self._parent_window_id = parent_window_id
        self._renderer.launch(
            display=self._display,
            parent_window_id=parent_window_id,
        )

    def stop(self) -> None:
        """! @brief Stop the native renderer and forget the parent window.
        @param self Instance of MapRuntime.
        """
        self._renderer.stop()
        self._parent_window_id = None


class StateIngressRuntime:
    """! @brief Decode transport messages, present them, and dispatch UI-ready state."""

    _UI_DRAIN_INTERVAL_MS = 16

    def __init__(
        self,
        *,
        schedule_ui: Callable[[int, Callable[[], None]], object],
        apply_vehicle_state: Callable[[VehiclePresentationState], None],
        apply_engine_analysis: Callable[[EngineAnalysis], None],
        apply_trip_state: Callable[[TripPresentationState], None],
        vehicle_configuration: VehicleConfiguration | None = None,
        apply_position_state: Callable[[PositionPresentationState], None],
        apply_attitude_state: Callable[[AttitudePresentationState], None],
        apply_route_guidance_state: Callable[[RouteGuidanceStateMessage], None],
        apply_weather_alert: Callable[[WeatherAlertPresentationState], None] = lambda _state: None,
        dispatcher: MessageDispatcher | None = None,
    ) -> None:
        """! @brief Register decoder callbacks and bind retained bus state to the Tk scheduler.
        @param self Instance of StateIngressRuntime.
        @param schedule_ui Callback that schedules retained message delivery on the UI thread.
        @param apply_vehicle_state UI sink for decoded vehicle state from the subscriber.
        @param apply_engine_analysis UI sink for decoded engine analysis from the subscriber.
        @param apply_trip_state UI sink for decoded trip state from the subscriber.
        @param vehicle_configuration Vehicle configuration used for presentation and units.
        @param apply_position_state UI sink for decoded position state from the subscriber.
        @param apply_attitude_state UI sink for decoded attitude state from the subscriber.
        @param apply_route_guidance_state UI sink for decoded route guidance state from the
            subscriber.
        @param apply_weather_alert UI sink for decoded weather alert from the subscriber.
        @param dispatcher UI dispatcher for delivering work to the Tk thread.
        """
        self._schedule_ui = schedule_ui
        self._apply_vehicle_state = apply_vehicle_state
        self._apply_engine_analysis = apply_engine_analysis
        if vehicle_configuration is None:
            vehicle_configuration = VehicleConfiguration()
        self._engine_analyzer = EngineAnalyzer(vehicle_configuration)
        self._apply_trip_state = apply_trip_state
        self._apply_position_state = apply_position_state
        self._apply_attitude_state = apply_attitude_state
        self._apply_route_guidance_state = apply_route_guidance_state
        self._apply_weather_alert = apply_weather_alert
        self._pending_ui: SimpleQueue[Callable[[], None]] = SimpleQueue()
        self._closing = False
        self._dispatcher = dispatcher or MessageDispatcher(
            ZeroMqSubscriber(LOCAL_SUBSCRIBER_ENDPOINT),
            error_handler=self._on_bus_error,
        )
        self._dispatcher.register(
            VEHICLE_STATE_TOPIC,
            decode_vehicle_state,
            self._on_vehicle_message,
        )
        self._dispatcher.register(
            TRIP_STATE_TOPIC,
            decode_trip_state,
            self._on_trip_message,
        )
        self._dispatcher.register(
            POSITION_STATE_TOPIC,
            decode_position_state,
            self._on_position_message,
        )
        self._dispatcher.register(
            ATTITUDE_STATE_TOPIC,
            decode_attitude_state,
            self._on_attitude_message,
        )
        self._dispatcher.register(
            ROUTE_GUIDANCE_STATE_TOPIC,
            decode_route_guidance_state,
            self._on_route_guidance_message,
        )
        self._dispatcher.register(
            WEATHER_ALERT_TOPIC,
            decode_weather_alert,
            self._on_weather_alert_message,
        )

    def set_vehicle_configuration(
        self,
        configuration: VehicleConfiguration,
    ) -> None:
        """! @brief Apply vehicle-specific interpretation settings to future snapshots.
        @param self Instance of StateIngressRuntime.
        @param configuration Current configuration snapshot.
        """
        self._engine_analyzer = EngineAnalyzer(configuration)

    def start(self) -> None:
        """! @brief Start UI draining on the Tk thread, then start transport ingress.
        @param self Instance of StateIngressRuntime.
        """
        self._closing = False
        self._schedule_ui(0, self._drain_ui_queue)
        self._dispatcher.start()

    def close(self) -> None:
        """! @brief Reject further UI delivery and close the message dispatcher.
        @param self Instance of StateIngressRuntime.
        """
        self._closing = True
        self._dispatcher.close()
        self._discard_pending_ui()

    def _schedule_state(self, callback: Callable[[], None]) -> None:
        """Queue UI work without crossing into Tk from a dispatcher worker.

        MessageDispatcher handlers run on ThreadPoolExecutor workers. Calling
        ``Tk.after`` from those workers can block waiting for Tk's main loop,
        particularly while the window is being destroyed. Keep that boundary
        thread-safe by making workers enqueue callbacks only. ``start()``
        installs the queue drain from the UI thread before ingress begins.
        """
        if not self._closing:
            self._pending_ui.put(callback)

    def _drain_ui_queue(self) -> None:
        """Apply pending presentation state from the Tk/main thread."""
        if self._closing:
            self._discard_pending_ui()
            return

        while True:
            try:
                callback = self._pending_ui.get_nowait()
            except Empty:
                break
            callback()

        if not self._closing:
            self._schedule_ui(self._UI_DRAIN_INTERVAL_MS, self._drain_ui_queue)

    def _discard_pending_ui(self) -> None:
        while True:
            try:
                self._pending_ui.get_nowait()
            except Empty:
                return

    def _on_vehicle_message(self, message) -> None:
        state = VehiclePresenter.present(message.data)
        analysis = self._engine_analyzer.analyze(message.data)
        self._schedule_state(
            lambda: (
                self._apply_vehicle_state(state),
                self._apply_engine_analysis(analysis),
            )
        )

    def _on_trip_message(self, message) -> None:
        state = TripPresenter.present(message.data)
        self._schedule_state(lambda: self._apply_trip_state(state))

    def _on_position_message(self, message) -> None:
        state = NavigationPresenter.present_position(message.data)
        self._schedule_state(lambda: self._apply_position_state(state))

    def _on_attitude_message(self, message) -> None:
        state = NavigationPresenter.present_attitude(message.data)
        self._schedule_state(lambda: self._apply_attitude_state(state))

    def _on_route_guidance_message(self, message: RouteGuidanceStateMessage) -> None:
        self._schedule_state(lambda: self._apply_route_guidance_state(message))

    def _on_weather_alert_message(self, message) -> None:
        state = WeatherAlertPresenter.present(message.data)
        self._schedule_state(lambda: self._apply_weather_alert(state))

    @staticmethod
    def _on_bus_error(topic, error: Exception) -> None:
        print(f"WARNING: {topic}: {type(error).__name__}: {error}")
