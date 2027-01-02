# SPDX-License-Identifier: MIT
"""Toolkit-independent aircraft presentation controller."""

from collections.abc import Iterable
from dataclasses import replace
from math import isfinite

from navigationforge.geospatial import distance_m, initial_bearing_rad

from controllers.adsb.aircraft_camera_controller import AircraftCameraController
from ui.adsb.aircraft_details_ui_if import (
    AircraftDetailsRequestHandlerIf,
    AircraftDetailsState,
    AircraftDetailsUiIf,
)
from ui.adsb.aircraft_overlay_request_handler_if import AircraftOverlayRequestHandlerIf
from ui.adsb.aircraft_overlay_state import AircraftOverlayState, AircraftPoint
from ui.adsb.aircraft_overlay_ui_if import AircraftOverlayUiIf
from ui.navigation import GeoPoint, MapRequestHandlerIf
from ui.navigation.aircraft_camera_if import (
    AircraftCameraBackend,
    AircraftCameraMode,
    AircraftCameraState,
)


class AircraftOverlayController(AircraftOverlayRequestHandlerIf, AircraftDetailsRequestHandlerIf):
    def __init__(
        self,
        view: AircraftOverlayUiIf,
        *,
        visible: bool = True,
        camera: MapRequestHandlerIf | None = None,
    ) -> None:
        self._view = view
        self._camera = camera
        self._tracked: AircraftCameraController | None = None
        self._published_camera = AircraftCameraState()
        self._last_follow_point: GeoPoint | None = None
        self._details_ui: AircraftDetailsUiIf | None = None
        self._details_expanded = False
        self._vehicle: GeoPoint | None = None
        self._state = AircraftOverlayState(enabled=visible)
        self._publish()

    @property
    def state(self) -> AircraftOverlayState:
        return self._state

    def attach_aircraft_camera(self, backend: AircraftCameraBackend) -> None:
        self._tracked = AircraftCameraController(backend)

    def _publish(self) -> None:
        if self._tracked is not None:
            self._tracked.observe(self._selected())
        elif self._camera is not None:
            point = next(
                (
                    item.position
                    for item in self._state.aircraft
                    if self._state.enabled
                    and item.icao.upper() == self._state.follow_icao
                    and not item.stale
                ),
                None,
            )
            if (
                point is not None
                and point != self._last_follow_point
                and isfinite(point.latitude_rad)
                and isfinite(point.longitude_rad)
            ):
                self._camera.request_center_on(point)
            self._last_follow_point = point
        self._view.set_aircraft_overlay_state(self._state)
        self._publish_details()

    def _selected(self) -> AircraftPoint | None:
        return next(
            (
                item
                for item in self._state.aircraft
                if item.icao.upper() == self._state.selected_icao
            ),
            None,
        )

    def _publish_details(self) -> None:
        if self._details_ui is None:
            return
        selected = self._selected()
        camera = self._tracked.state if self._tracked is not None else AircraftCameraState()
        self._published_camera = camera
        distance, bearing = relative_position(
            self._vehicle, selected.position if selected and not selected.stale else None
        )
        self._details_ui.set_aircraft_details_state(
            AircraftDetailsState(
                aircraft=selected,
                expanded=self._details_expanded and selected is not None,
                following=(
                    camera.mode is AircraftCameraMode.OVERHEAD
                    if self._tracked is not None
                    else selected is not None and self._state.follow_icao == selected.icao.upper()
                ),
                camera=camera,
                stale=selected is not None and selected.stale,
                trail_visible=self._state.trail_visible,
                distance_m=distance,
                bearing_rad=bearing,
                status=self._state.status,
            )
        )

    def update_vehicle_position(self, point: GeoPoint | None) -> None:
        """Update relative aircraft measurements from the live vehicle fix."""
        self._vehicle = point
        self._publish_details()

    def set_ui(self, ui: AircraftDetailsUiIf | None) -> None:
        self._details_ui = ui
        if ui is None and self._tracked is not None:
            self._tracked.stop()
        if ui is None and self._state.follow_icao is not None:
            self.request_aircraft_follow(None)
        self._publish_details()

    def request_aircraft_details_expanded(self, expanded: bool) -> None:
        if not expanded:
            self.request_aircraft_selection(None)
            return
        self._details_expanded = self._state.selected_icao is not None
        self._publish_details()

    def request_selected_aircraft_follow(self, enabled: bool) -> None:
        if self._tracked is not None:
            self.request_aircraft_camera(AircraftCameraMode.OVERHEAD if enabled else None)
        else:
            self.request_aircraft_follow(self._state.selected_icao if enabled else None)

    def request_aircraft_camera(self, mode: AircraftCameraMode | None) -> None:
        if self._tracked is not None:
            self._tracked.request(mode)
            self._publish_details()

    def poll_aircraft_camera(self) -> None:
        if self._tracked is not None:
            self._tracked.tick()
            if self._tracked.state != self._published_camera:
                self._publish_details()

    def request_selected_aircraft_trail(self, visible: bool) -> None:
        if self._state.selected_icao is None or self._state.trail_visible == visible:
            return
        self._state = replace(self._state, trail_visible=visible)
        self._publish()

    def set_aircraft(self, aircraft: Iterable[AircraftPoint]) -> None:
        """Replace the full snapshot, dropping selections that have expired."""
        aircraft = tuple(aircraft)
        ids = {item.icao.upper() for item in aircraft}
        selected = self._state.selected_icao
        follow = self._state.follow_icao
        self._state = replace(
            self._state,
            aircraft=aircraft,
            selected_icao=selected if selected in ids else None,
            follow_icao=follow if follow in ids else None,
        )
        if self._state.selected_icao is None:
            self._details_expanded = False
        self._publish()

    def request_aircraft_visible(self, visible: bool) -> None:
        if not visible:
            self._details_expanded = False
        self._state = replace(
            self._state,
            enabled=visible,
            selected_icao=self._state.selected_icao if visible else None,
            follow_icao=self._state.follow_icao if visible else None,
        )
        self._publish()

    def request_aircraft_selection(self, icao: str | None) -> None:
        icao = icao.upper() if icao else None
        if icao and icao not in {item.icao.upper() for item in self._state.aircraft}:
            icao = None
        self._details_expanded = icao is not None
        self._state = replace(
            self._state,
            selected_icao=icao,
            follow_icao=self._state.follow_icao if self._state.follow_icao == icao else None,
        )
        self._publish()

    def request_aircraft_follow(self, icao: str | None) -> None:
        icao = icao.upper() if icao else None
        if icao and icao not in {item.icao.upper() for item in self._state.aircraft}:
            icao = None
        if self._state.follow_icao != icao:
            self._last_follow_point = None
            self._state = replace(self._state, follow_icao=icao)
            self._publish()

    def request_aircraft_replay(self) -> None:
        self._publish()


def relative_position(
    origin: GeoPoint | None, target: GeoPoint | None
) -> tuple[float | None, float | None]:
    """Return horizontal great-circle distance and initial true bearing."""
    if origin is None or target is None:
        return None, None
    if not all(
        isfinite(value)
        for value in (
            origin.latitude_rad,
            origin.longitude_rad,
            target.latitude_rad,
            target.longitude_rad,
        )
    ):
        return None, None
    separation_m = distance_m(origin, target)
    if separation_m < 0.001:
        return separation_m, None
    try:
        bearing_rad = initial_bearing_rad(origin, target)
    except ValueError:
        bearing_rad = None
    return separation_m, bearing_rad
