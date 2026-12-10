# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Settings presentation for Home and Work shortcuts."""

from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from ui.navigation.destination_setup_request_handler_if import SavedDestination


class SavedPlaceKey(str, Enum):
    """The two saved-destination slots."""

    HOME = "home"
    WORK = "work"


@dataclass(frozen=True, slots=True)
class SavedPlacesSettingsState:
    """The current values and any outcome from saving a destination."""

    home: SavedDestination | None = None
    work: SavedDestination | None = None
    status: str = ""


class SavedPlacesSettingsRequestHandlerIf(Protocol):
    """Read and update saved shortcut positions from Settings."""

    @property
    def state(self) -> SavedPlacesSettingsState:
        """Return the latest saved destination values.

        @return Current immutable Home and Work presentation state.
        """
        ...

    def request_use_current_location(self, key: SavedPlaceKey) -> None:
        """Save the latest usable live location as the selected shortcut.

        @param key Shortcut slot to update.
        """
        ...

    def request_choose_on_map(self, key: SavedPlaceKey) -> None:
        """Begin explicit map selection for the selected shortcut.

        @param key Shortcut slot to update after confirmation.
        """
        ...
