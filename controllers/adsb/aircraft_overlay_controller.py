# SPDX-License-Identifier: MIT
"""Toolkit-independent aircraft presentation controller."""

from dataclasses import replace

from ui.adsb.aircraft_details_ui_if import (
    AircraftDetailsRequestHandlerIf,
    AircraftDetailsState,
    AircraftDetailsUiIf,
)
from ui.adsb.aircraft_overlay_request_handler_if import AircraftOverlayRequestHandlerIf
from ui.adsb.aircraft_overlay_state import AircraftOverlayState


class AircraftOverlayController(AircraftOverlayRequestHandlerIf, AircraftDetailsRequestHandlerIf):
    def __init__(self, view, *, visible=True):
        self._view = view
        self._details_ui: AircraftDetailsUiIf | None = None
        self._details_expanded = False
        self._state = AircraftOverlayState(enabled=visible)
        self._publish()

    @property
    def state(self):
        return self._state

    def _publish(self):
        self._view.set_aircraft_overlay_state(self._state)
        self._publish_details()

    def _publish_details(self) -> None:
        if self._details_ui is None:
            return
        selected = next(
            (
                item
                for item in self._state.aircraft
                if item.icao.upper() == self._state.selected_icao
            ),
            None,
        )
        self._details_ui.set_aircraft_details_state(
            AircraftDetailsState(
                aircraft=selected,
                expanded=self._details_expanded and selected is not None,
                following=selected is not None and self._state.follow_icao == selected.icao.upper(),
                status=self._state.status,
            )
        )

    def set_ui(self, ui: AircraftDetailsUiIf | None) -> None:
        self._details_ui = ui
        self._publish_details()

    def request_aircraft_details_expanded(self, expanded: bool) -> None:
        self._details_expanded = expanded and self._state.selected_icao is not None
        self._publish_details()

    def request_selected_aircraft_follow(self, enabled: bool) -> None:
        self.request_aircraft_follow(self._state.selected_icao if enabled else None)

    def set_aircraft(self, aircraft):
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

    def request_aircraft_visible(self, visible):
        self._state = replace(self._state, enabled=bool(visible))
        self._publish()

    def request_aircraft_selection(self, icao):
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

    def request_aircraft_follow(self, icao):
        icao = icao.upper() if icao else None
        if icao and icao not in {item.icao.upper() for item in self._state.aircraft}:
            icao = None
        self._state = replace(self._state, follow_icao=icao)
        self._publish()

    def request_aircraft_replay(self):
        self._publish()
