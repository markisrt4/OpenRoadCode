# SPDX-License-Identifier: MIT
"""Toolkit-independent aircraft details presentation and selection requests."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.navigation import GeoPoint


@dataclass(frozen=True, slots=True)
class AircraftDetailsState:
    """Immutable details snapshot; distances are SI and bearings are radians."""

    aircraft: AircraftPoint | None = None
    expanded: bool = False
    following: bool = False
    stale: bool = False
    distance_m: float | None = None
    bearing_rad: float | None = None
    status: str = ""
    trail_visible: bool = True


class AircraftDetailsUiIf(ABC):
    @abstractmethod
    def set_aircraft_details_state(self, state: AircraftDetailsState) -> None:
        """Present the complete details snapshot.
        @param state Immutable aircraft details state.
        """
        ...


class AircraftDetailsRequestHandlerIf(ABC):
    def set_overhead_center(self, center: Callable[[GeoPoint], None] | None) -> None:
        """Bind an optional overhead camera position sink."""

    @abstractmethod
    def set_ui(self, ui: AircraftDetailsUiIf | None) -> None:
        """Bind or detach the transient aircraft details presentation.
        @param ui Presentation consumer, or None to detach.
        """
        ...

    @abstractmethod
    def request_aircraft_selection(self, icao: str | None) -> None:
        """Select an aircraft by stable identity or clear the selection.
        @param icao ICAO address, or None to clear.
        """
        ...

    @abstractmethod
    def request_aircraft_details_expanded(self, expanded: bool) -> None:
        """Request details rail visibility.
        @param expanded Whether the rail should be visible.
        """
        ...

    @abstractmethod
    def request_selected_aircraft_follow(self, enabled: bool) -> None:
        """Request overhead following of the selected aircraft.
        @param enabled Whether aircraft following is requested.
        """
        ...

    @abstractmethod
    def request_selected_aircraft_trail(self, visible: bool) -> None:
        """Show or hide the selected aircraft's retained map trail.
        @param visible Whether the selected trail should be drawn.
        """
        ...


class AircraftSelectionSourceIf(Protocol):
    """UI-thread access to pending aircraft selection events."""

    def poll(self) -> str | None:
        """Poll for a pending aircraft selection.
        @return Aircraft identity, or None when no selection is pending.
        """
        ...
