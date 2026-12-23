# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief HOME-screen assembly for the integrated orcUi Tk frontend."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from apps.orcUi.frontend.tk.presentation_state import OrcUiPresentationState
from apps.orcUi.navigation_presenter import (
    AttitudePresentationState,
    PositionPresentationState,
)
from apps.orcUi.trip_presenter import TripPresentationState
from apps.orcUi.vehicle_presenter import VehiclePresentationState
from frontends.tk.tk_screen import TkScreen
from frontends.tk.tk_screen_host_if import TkScreenHostIf
from ui.automotive.automotive_telemetry_profile import AutomotiveTelemetryProfile
from ui.calendar.calendar_presentation_if import AppointmentMonitorIf
from ui.navigation import MapRequestHandlerIf
from ui.navigation.map_runtime_if import MapRuntimeIf
from ui.navigation.navigation_places_request_handler_if import NavigationCameraState
from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitState
from ui.screen_ui_if import ScreenId
from ui.theme import ThemeBundle

from .context_rail import ContextRail
from .home_map_panel import HomeMapPanel
from .shell_content import add_summary, panel


def build_home_screen(
    parent: tk.Frame,
    *,
    map_request_handler: MapRequestHandlerIf,
    theme: ThemeBundle,
    vehicle_state: VehiclePresentationState,
    trip_state: TripPresentationState,
    position_state: PositionPresentationState,
    attitude_state: AttitudePresentationState,
    on_expand_context: Callable[[str], None],
    radio_factory: Callable[[tk.Misc], tk.Widget] | None,
    media_factory: Callable[[tk.Misc], tk.Widget] | None,
    visualizer_factory: Callable[[tk.Misc], tk.Widget] | None = None,
    in_process: bool = False,
    observe_camera: Callable[[], NavigationCameraState | None] | None = None,
    radar_enabled: Callable[[], bool] = lambda: False,
    on_radar_toggle: Callable[[bool], None] | None = None,
) -> tuple[HomeMapPanel, ContextRail]:
    """! @brief Build HOME content and return the stateful child widgets.
    @param parent Tk widget that owns the new child.
    @param in_process Whether the native renderer runs inside the application.
    @param observe_camera Optional owner-thread camera state callback.
    @param map_request_handler Sink for semantic map camera and gesture requests.
    @param theme Current UI theme used for rendering.
    @param vehicle_state Vehicle telemetry snapshot already transformed for presentation.
    @param trip_state Trip telemetry already transformed for presentation.
    @param position_state Immutable position telemetry already prepared for display.
    @param attitude_state Immutable orientation telemetry already prepared for display.
    @param on_expand_context Open the full view of the selected dashboard context page.
    @param radio_factory Factory creating the Home radio presentation.
    @param media_factory Factory creating Home media presentation.
    @param visualizer_factory Optional factory creating Home's visualizer widget.
    @param radar_enabled Whether radar overlay is enabled at construction.
    @param on_radar_toggle Callback handling the radar toggle request from the map controls.
    @return The stateful child widgets.
    """
    ui = theme.ui
    parent.grid_columnconfigure(0, weight=1)
    parent.grid_columnconfigure(1, weight=0, minsize=ContextRail.WIDTH)
    parent.grid_rowconfigure(0, weight=1)
    parent.grid_rowconfigure(1, weight=0)

    map_panel = HomeMapPanel(
        parent,
        map_request_handler=map_request_handler,
        theme=theme,
        in_process=in_process,
        observe_camera=observe_camera,
        radar_enabled=radar_enabled if not in_process else lambda: False,
        on_radar_toggle=on_radar_toggle if not in_process else None,
    )
    map_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 5), pady=(0, 5))

    context = ContextRail(parent, on_expand=on_expand_context, theme=theme)
    context.update_vehicle_state(vehicle_state)
    context.update_trip_state(trip_state)
    context.update_position_state(position_state)
    context.update_attitude_state(attitude_state)
    context.grid(row=0, column=1, rowspan=2, sticky="nsew", padx=(5, 0))

    lower = tk.Frame(parent, bg=ui.background, height=244)
    lower.grid_propagate(False)
    lower.grid(row=1, column=0, sticky="nsew", padx=(0, 5), pady=(5, 0))
    lower.grid_columnconfigure(0, weight=1, uniform="home_cards")
    lower.grid_columnconfigure(1, weight=1, uniform="home_cards")
    lower.grid_rowconfigure(0, weight=1)
    lower.grid_rowconfigure(1, weight=0, minsize=48 if visualizer_factory is not None else 0)

    radio = panel(lower, "RADIO", ui.accent_warning, theme=theme, icon="◉", compact=True)
    radio.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
    if radio_factory is None:
        add_summary(
            radio,
            "No radio active",
            "Choose RF or streaming",
            theme=theme,
        )
    else:
        radio_factory(radio).pack(fill=tk.BOTH, expand=True)

    media = panel(lower, "MEDIA", ui.accent_primary, theme=theme, icon="♫", compact=True)
    media.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
    if media_factory is None:
        add_summary(media, "No media", "Playback service", theme=theme)
    else:
        media_factory(media).pack(fill=tk.BOTH, expand=True)

    if visualizer_factory is not None:
        visualizer = visualizer_factory(lower)
        visualizer.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(5, 0))

    return map_panel, context


class HomeScreen(TkScreen):
    """! @brief Own the HOME destination and its transient Tk presentation."""

    SCREEN_ID = ScreenId("HOME")

    def __init__(
        self,
        host: TkScreenHostIf,
        *,
        map_runtime: MapRuntimeIf,
        map_request_handler: MapRequestHandlerIf,
        theme_bundle: Callable[[], ThemeBundle],
        presentation: OrcUiPresentationState,
        telemetry_profile_request: (Callable[[AutomotiveTelemetryProfile], None] | None),
        on_expand_context: Callable[[str], None],
        radar_enabled: Callable[[], bool] = lambda: False,
        on_radar_toggle: Callable[[bool], None] | None = None,
        refresh_radar: Callable[[], None] | None = None,
    ) -> None:
        """! @brief Bind Home screen dependencies and retain presentation across visits.
        @param self Instance of HomeScreen.
        @param host Local service host or address.
        @param map_runtime Runtime that owns map renderer lifecycle.
        @param map_request_handler Sink for semantic map camera and gesture requests.
        @param theme_bundle Current palette and theme assets.
        @param presentation Application presentation state or binding used by the composed view.
        @param telemetry_profile_request Optional callback requesting the profile for the active
            screen.
        @param on_expand_context Open the full view of the selected dashboard context page.
        @param radar_enabled Whether radar overlay is enabled at construction.
        @param on_radar_toggle Callback handling the radar toggle request from the map controls.
        @param refresh_radar Callback requesting fresh radar imagery.
        """
        super().__init__(self.SCREEN_ID)
        self._host = host
        self._map_runtime = map_runtime
        self._map_request_handler = map_request_handler
        self._theme_bundle = theme_bundle
        self._presentation = presentation
        self._telemetry_profile_request = telemetry_profile_request
        self._on_expand_context = on_expand_context
        self._radar_enabled = radar_enabled
        self._on_radar_toggle = on_radar_toggle
        self._refresh_radar = refresh_radar

        self._appointment_monitor: AppointmentMonitorIf | None = None
        self._calendar_factory: Callable[[tk.Misc], tk.Widget] | None = None
        self._radio_factory: Callable[[tk.Misc], tk.Widget] | None = None
        self._media_factory: Callable[[tk.Misc], tk.Widget] | None = None
        self._visualizer_factory: Callable[[tk.Misc], tk.Widget] | None = None
        self._map_panel: HomeMapPanel | None = None
        self._context_rail: ContextRail | None = None
        self._context_selection: tuple[str, dict[str, int]] | None = None
        self._road_speed_limit = RoadSpeedLimitState()

    @property
    def context_rail(self) -> ContextRail | None:
        """! @brief Return the active HOME context rail, when HOME is displayed.
        @param self Instance of HomeScreen.
        @return The active HOME context rail, when HOME is displayed.
        """
        return self._context_rail

    def set_calendar_factory(
        self, factory: Callable[[tk.Misc], tk.Widget], monitor: AppointmentMonitorIf
    ) -> None:
        """! @brief Bind the Home calendar factory and upcoming-appointment monitor.
        @param self Instance of HomeScreen.
        @param factory Factory creating the object or widget used by this feature.
        @param monitor Appointment monitor bound to the calendar view.
        """
        self._appointment_monitor = monitor
        self._calendar_factory = factory

    def set_radio_factory(
        self,
        factory: Callable[[tk.Misc], tk.Widget] | None,
    ) -> None:
        """! @brief Install the radio-owned HOME presentation factory.
        @param self Instance of HomeScreen.
        @param factory Factory creating the object or widget used by this feature.
        """
        self._radio_factory = factory

    def set_media_factory(
        self,
        factory: Callable[[tk.Misc], tk.Widget] | None,
    ) -> None:
        """! @brief Install the media-owned HOME presentation factory.
        @param self Instance of HomeScreen.
        @param factory Factory creating the object or widget used by this feature.
        """
        self._media_factory = factory

    def set_visualizer_factory(
        self,
        factory: Callable[[tk.Misc], tk.Widget] | None,
    ) -> None:
        """! @brief Bind the optional visualizer widget factory for Home.
        @param self Instance of HomeScreen.
        @param factory Factory creating the object or widget used by this feature.
        """
        self._visualizer_factory = factory

    def apply_vehicle_state(self, state: VehiclePresentationState) -> None:
        """! @brief Refresh the mounted HOME vehicle summary.
        @param self Instance of HomeScreen.
        @param state Immutable vehicle telemetry already prepared for display.
        """
        context = self._context_rail
        if context is not None and context.winfo_exists():
            context.update_vehicle_state(state)

    def set_road_speed_limit(self, state: RoadSpeedLimitState) -> None:
        """! @brief Retain the latest limit even while the Home widgets are unmounted.
        @param self Instance of HomeScreen.
        @param state Immutable road limit in metres per second and road name.
        """
        self._road_speed_limit = state
        self._apply_road_speed_limit()

    def _apply_road_speed_limit(self) -> None:
        context = self._context_rail
        if context is not None and context.winfo_exists():
            context.set_road_speed_limit(self._road_speed_limit)

    def apply_trip_state(self, state: TripPresentationState) -> None:
        """! @brief Refresh the mounted HOME trip summary.
        @param self Instance of HomeScreen.
        @param state Immutable trip telemetry already prepared for display.
        """
        context = self._context_rail
        if context is not None and context.winfo_exists():
            context.update_trip_state(state)

    def apply_position_state(self, state: PositionPresentationState) -> None:
        """! @brief Refresh the mounted HOME position summary.
        @param self Instance of HomeScreen.
        @param state Immutable position telemetry already prepared for display.
        """
        context = self._context_rail
        if context is not None and context.winfo_exists():
            context.update_position_state(state)

    def apply_attitude_state(self, state: AttitudePresentationState) -> None:
        """! @brief Refresh the mounted HOME attitude summary.
        @param self Instance of HomeScreen.
        @param state Immutable orientation telemetry already prepared for display.
        """
        context = self._context_rail
        if context is not None and context.winfo_exists():
            context.update_attitude_state(state)

    def show(self) -> None:
        """! @brief Build HOME content and start its embedded map renderer.
        @param self Instance of HomeScreen.
        """
        self._remember_context()
        if self._map_panel is not None:
            self._map_panel.stop_input()
        self._map_runtime.stop()
        self._host.activate_screen(self)
        self._host.clear_screen_content()
        self._host.set_screen_title("")

        self._map_panel, self._context_rail = build_home_screen(
            self._host.screen_parent,
            map_request_handler=self._map_request_handler,
            theme=self._theme_bundle(),
            vehicle_state=self._presentation.vehicle,
            trip_state=self._presentation.trip,
            position_state=self._presentation.position,
            attitude_state=self._presentation.attitude,
            on_expand_context=self._on_expand_context,
            radio_factory=self._radio_factory,
            media_factory=self._media_factory,
            visualizer_factory=self._visualizer_factory,
            in_process=getattr(self._map_runtime, "in_process", False) is True,
            observe_camera=getattr(self._map_runtime, "observe_camera", None),
            radar_enabled=self._radar_enabled,
            on_radar_toggle=self._on_radar_toggle,
        )

        if self._calendar_factory is not None and self._appointment_monitor is not None:
            self._context_rail.set_calendar_factory(
                self._calendar_factory, self._appointment_monitor
            )
        if self._context_selection is not None:
            self._context_rail.restore_selection(self._context_selection)

        self._apply_road_speed_limit()
        if self._telemetry_profile_request is not None:
            self._telemetry_profile_request(AutomotiveTelemetryProfile.HOME)

        self._host.screen_parent.update_idletasks()
        self._start_map_renderer()
        if (
            self._refresh_radar is not None
            and getattr(self._map_runtime, "in_process", False) is not True
        ):
            for delay_ms in (300, 700, 1200, 2500, 5000, 10000):
                self._host.schedule_ui_callback(delay_ms, self._refresh_map_radar)

    def hide(self) -> None:
        """! @brief Stop transient HOME resources when navigating away.
        @param self Instance of HomeScreen.
        """
        self._remember_context()
        if self._map_panel is not None:
            self._map_panel.stop_input()
        self._map_runtime.stop()
        self._map_panel = None
        self._context_rail = None

    def _remember_context(self) -> None:
        context = self._context_rail
        if context is not None and context.winfo_exists():
            self._context_selection = context.selection()

    def refresh_radar_state(self) -> None:
        """! @brief Refresh the mounted Home toggle after shared radar-state changes.
        @param self Instance of HomeScreen.
        """
        panel = self._map_panel
        if panel is not None and panel.winfo_exists():
            panel._render_radar_state()

    def _refresh_map_radar(self) -> None:
        panel = self._map_panel
        if panel is not None and panel.winfo_exists() and self._refresh_radar is not None:
            self._refresh_radar()
            panel._radar_button.lift()

    def _start_map_renderer(self) -> None:
        panel = self._map_panel
        if panel is None:
            return

        try:
            self._map_runtime.launch(panel.map_host_window_id)
            error = self._map_runtime.state.error
            if isinstance(error, str) and error:
                print(f"WARNING: map renderer: {error}")
        except (OSError, RuntimeError) as error:
            print(f"WARNING: map renderer: {type(error).__name__}: {error}")
