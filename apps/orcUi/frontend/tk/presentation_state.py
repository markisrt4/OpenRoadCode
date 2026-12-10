# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Presentation-state ownership for the integrated orcUi shell."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from apps.orcUi.navigation_presenter import (
    AttitudePresentationState,
    PositionPresentationState,
)
from apps.orcUi.trip_presenter import TripPresentationState
from apps.orcUi.vehicle_presenter import VehiclePresentationState
from messaging.contracts.route_guidance import RouteGuidanceStateMessage
from ui.automotive.engine_analysis import (
    EngineAnalysis,
    EngineLoadLevel,
    EngineOperatingMode,
    FuelControlMode,
    FuelCorrectionStatus,
    MixtureMode,
    TrackingQuality,
)
from ui.weather import WeatherAlertUiEvent


def _empty_engine_analysis() -> EngineAnalysis:
    return EngineAnalysis(
        operating_mode=EngineOperatingMode.UNKNOWN,
        fuel_control_mode=FuelControlMode.UNKNOWN,
        mixture_mode=MixtureMode.UNKNOWN,
        mixture_tracking=TrackingQuality.UNKNOWN,
        throttle_tracking=TrackingQuality.UNKNOWN,
        fuel_correction_status=FuelCorrectionStatus.UNKNOWN,
        load_level=EngineLoadLevel.UNKNOWN,
        engine_running=None,
        warmed_up=None,
        enrichment_active=None,
        high_load=None,
        forced_induction_active=None,
        fuel_trim_total=None,
        mixture_tracking_error=None,
        throttle_tracking_error=None,
    )


@dataclass
class OrcUiPresentationState:
    """! @brief Hold the latest presented state independent of mounted Tk widgets."""

    vehicle: VehiclePresentationState = field(default_factory=VehiclePresentationState)
    trip: TripPresentationState = field(default_factory=TripPresentationState)
    position: PositionPresentationState = field(default_factory=PositionPresentationState)
    attitude: AttitudePresentationState = field(default_factory=AttitudePresentationState)
    engine_analysis: EngineAnalysis = field(default_factory=_empty_engine_analysis)
    weather_alert: WeatherAlertUiEvent | None = None
    route_guidance: RouteGuidanceStateMessage | None = None
    _vehicle_observers: list[Callable[[VehiclePresentationState], None]] = field(
        default_factory=list,
        init=False,
        repr=False,
    )
    _trip_observers: list[Callable[[TripPresentationState], None]] = field(
        default_factory=list,
        init=False,
        repr=False,
    )
    _position_observers: list[Callable[[PositionPresentationState], None]] = field(
        default_factory=list,
        init=False,
        repr=False,
    )
    _attitude_observers: list[Callable[[AttitudePresentationState], None]] = field(
        default_factory=list,
        init=False,
        repr=False,
    )
    _weather_alert_observers: list[Callable[[WeatherAlertUiEvent | None], None]] = field(
        default_factory=list,
        init=False,
        repr=False,
    )
    _route_guidance_observers: list[Callable[[RouteGuidanceStateMessage], None]] = field(
        default_factory=list,
        init=False,
        repr=False,
    )
    _engine_analysis_observers: list[Callable[[EngineAnalysis], None]] = field(
        default_factory=list,
        init=False,
        repr=False,
    )

    def observe_vehicle(
        self,
        observer: Callable[[VehiclePresentationState], None],
    ) -> None:
        """! @brief Subscribe to future vehicle presentation updates.
        @param self Instance of OrcUiPresentationState.
        @param observer Callback receiving the published state.
        """
        self._vehicle_observers.append(observer)

    def observe_trip(
        self,
        observer: Callable[[TripPresentationState], None],
    ) -> None:
        """! @brief Subscribe to future trip presentation updates.
        @param self Instance of OrcUiPresentationState.
        @param observer Callback receiving the published state.
        """
        self._trip_observers.append(observer)

    def observe_position(
        self,
        observer: Callable[[PositionPresentationState], None],
    ) -> None:
        """! @brief Subscribe to future position presentation updates.
        @param self Instance of OrcUiPresentationState.
        @param observer Callback receiving the published state.
        """
        self._position_observers.append(observer)

    def observe_attitude(
        self,
        observer: Callable[[AttitudePresentationState], None],
    ) -> None:
        """! @brief Subscribe to future attitude presentation updates.
        @param self Instance of OrcUiPresentationState.
        @param observer Callback receiving the published state.
        """
        self._attitude_observers.append(observer)

    def observe_weather_alert(
        self,
        observer: Callable[[WeatherAlertUiEvent | None], None],
    ) -> None:
        """! @brief Subscribe to future shell-level Weather alert changes.
        @param self Instance of OrcUiPresentationState.
        @param observer Callback receiving the published state.
        """
        self._weather_alert_observers.append(observer)

    def observe_route_guidance(
        self,
        observer: Callable[[RouteGuidanceStateMessage], None],
    ) -> None:
        """! @brief Subscribe to future route-guidance presentation updates.
        @param self Instance of OrcUiPresentationState.
        @param observer Callback receiving the published state.
        """
        self._route_guidance_observers.append(observer)

    def observe_engine_analysis(
        self,
        observer: Callable[[EngineAnalysis], None],
    ) -> None:
        """! @brief Subscribe to future engine-analysis presentation updates.
        @param self Instance of OrcUiPresentationState.
        @param observer Callback receiving the published state.
        """
        self._engine_analysis_observers.append(observer)

    def apply_vehicle(self, state: VehiclePresentationState) -> None:
        """! @brief Retain current vehicle presentation and notify a snapshot of observers.
        @param self Instance of OrcUiPresentationState.
        @param state Immutable vehicle telemetry already prepared for display.
        """
        self.vehicle = state
        for observer in tuple(self._vehicle_observers):
            observer(state)

    def apply_trip(self, state: TripPresentationState) -> None:
        """! @brief Retain current trip presentation and notify a snapshot of observers.
        @param self Instance of OrcUiPresentationState.
        @param state Immutable trip telemetry already prepared for display.
        """
        self.trip = state
        for observer in tuple(self._trip_observers):
            observer(state)

    def apply_position(self, state: PositionPresentationState) -> None:
        """! @brief Retain current position presentation and notify a snapshot of observers.
        @param self Instance of OrcUiPresentationState.
        @param state Immutable position telemetry already prepared for display.
        """
        self.position = state
        for observer in tuple(self._position_observers):
            observer(state)

    def apply_attitude(self, state: AttitudePresentationState) -> None:
        """! @brief Retain current attitude presentation and notify a snapshot of observers.
        @param self Instance of OrcUiPresentationState.
        @param state Immutable orientation telemetry already prepared for display.
        """
        self.attitude = state
        for observer in tuple(self._attitude_observers):
            observer(state)

    def apply_weather_alert(self, event: WeatherAlertUiEvent) -> None:
        """! @brief Apply correlated Weather alert lifecycle semantics.
        @param self Instance of OrcUiPresentationState.
        @param event Event delivered to this handler.
        """
        if event.operation == "active":
            self.weather_alert = event
        elif (
            event.operation == "cleared"
            and self.weather_alert is not None
            and self.weather_alert.correlation_id == event.correlation_id
        ):
            self.weather_alert = None
        else:
            return
        for observer in tuple(self._weather_alert_observers):
            observer(self.weather_alert)

    def apply_route_guidance(self, state: RouteGuidanceStateMessage) -> None:
        """! @brief Retain current guidance presentation and notify a snapshot of observers.
        @param self Instance of OrcUiPresentationState.
        @param state Current RouteGuidanceStateMessage snapshot.
        """
        self.route_guidance = state
        for observer in tuple(self._route_guidance_observers):
            observer(state)

    def apply_engine_analysis(self, analysis: EngineAnalysis) -> None:
        """! @brief Retain current engine analysis and notify a snapshot of observers.
        @param self Instance of OrcUiPresentationState.
        @param analysis Engine analysis snapshot with diagnostics and visual state.
        """
        self.engine_analysis = analysis
        for observer in tuple(self._engine_analysis_observers):
            observer(analysis)
