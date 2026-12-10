# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Toolkit-independent Android app installation choices."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from ui.navigation.poi_models import PoiIcon


class AndroidAppGroup(Enum):
    """Categories offered by the Android app catalog."""

    FOOD = "food"
    TRANSIT = "transit"


@dataclass(frozen=True, slots=True)
class AndroidAppChoice:
    """An app that the user can choose for Play Store handoff."""

    app_id: str
    name: str
    icon: PoiIcon | None = None


class AndroidAppCatalogRequestHandlerIf(Protocol):
    """List catalog choices and dispatch a user-selected Play Store listing."""

    def choices(self, group: AndroidAppGroup) -> tuple[AndroidAppChoice, ...]:
        """Return the selection options for a group.

        @param group App category to list.
        @return Catalog entries in display order.
        """
        ...

    def request_play_listing(self, app_id: str, complete: Callable[[str | None], None]) -> None:
        """Request an app listing.

        @param app_id Catalog entry selected by the user.
        @param complete UI-thread callback receiving an error or None on success.
        """
        ...

    def request_installed(
        self,
        group: AndroidAppGroup,
        complete: Callable[[tuple[AndroidAppChoice, ...], str | None], None],
    ) -> None:
        """Discover installed catalog apps in the requested group.

        @param group App category to inspect.
        @param complete UI-thread callback receiving the entries and an optional error.
        """
        ...

    def request_open_app(self, app_id: str, complete: Callable[[str | None], None]) -> None:
        """Open an installed app directly.

        @param app_id Catalog entry selected by the user.
        @param complete UI-thread callback receiving an error or None on success.
        """
        ...
