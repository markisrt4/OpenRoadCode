# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Save explicitly chosen Home and Work positions through the existing setup service."""

import math
import time
from collections.abc import Callable
from dataclasses import replace

from ui.navigation import GeoPoint
from ui.navigation.destination_setup_request_handler_if import (
    DestinationSetupRequestHandlerIf,
    SavedDestination,
)
from ui.navigation.location_sharing_if import LocationSnapshot
from ui.navigation.saved_places_settings_if import SavedPlaceKey, SavedPlacesSettingsState


class SavedPlacesSettingsController:
    """Handle live-fix and map confirmation without coupling to Settings widgets."""

    def __init__(
        self,
        setup: DestinationSetupRequestHandlerIf,
        choose_on_map: Callable[[SavedPlaceKey], None],
        *,
        clock: Callable[[], float] = time.time,
        legacy_position: Callable[[str], GeoPoint | None] = lambda _key: None,
    ) -> None:
        self._setup = setup
        self._choose_on_map = choose_on_map
        self._clock = clock
        self._location = LocationSnapshot()
        self._state = SavedPlacesSettingsState()
        try:
            def read(key: str) -> SavedDestination | None:
                destination = setup.current(key)
                if destination is None and (point := legacy_position(key)) is not None:
                    destination = SavedDestination(key, key.title(), "", point)
                return destination

            self._state = SavedPlacesSettingsState(read("home"), read("work"))
        except (OSError, ValueError):
            self._state = replace(self._state, status="Could not read saved destinations.")

    @property
    def state(self) -> SavedPlacesSettingsState:
        return self._state

    def update_location(self, snapshot: LocationSnapshot) -> None:
        """Retain the latest position observation without writing it to disk."""
        self._location = snapshot

    def request_use_current_location(self, key: SavedPlaceKey) -> None:
        snapshot = self._location
        if (
            snapshot.point is None
            or snapshot.is_cached
            or "simulat" in snapshot.source.casefold()
            or snapshot.sampled_at_s is None
            or not math.isfinite(snapshot.sampled_at_s)
            or not -5 <= self._clock() - snapshot.sampled_at_s <= 10
        ):
            self._state = replace(self._state, status="Wait for a fresh GPS fix or choose on map.")
            return
        self.save_position(key, snapshot.point)

    def request_choose_on_map(self, key: SavedPlaceKey) -> None:
        self._choose_on_map(key)

    def save_position(self, key: SavedPlaceKey, point: GeoPoint) -> bool:
        """Persist a confirmed position and report whether it was accepted."""
        previous = self._state.home if key is SavedPlaceKey.HOME else self._state.work
        address = previous.address if previous is not None and previous.position == point else ""
        label = previous.label if previous is not None else key.value.title()
        destination = SavedDestination(key.value, label, address, point)
        try:
            self._setup.save(destination)
        except (OSError, ValueError):
            self._state = replace(self._state, status=f"Could not save {key.value.title()}.")
            return False
        self._state = replace(
            self._state, **{key.value: destination}, status=f"{key.value.title()} saved."
        )
        return True
