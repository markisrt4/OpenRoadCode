# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Road matching provider contract independent of transport and rendering."""

from typing import Protocol

from ui.navigation.map_ui_if import GeoPoint
from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitState


class RoadLimitProvider(Protocol):
    def lookup(self, trace: tuple[GeoPoint, ...]) -> RoadSpeedLimitState:
        """Read mapped legal limits for a recent position trail.

        @param trace Recent geographic positions in radians.
        @return A normalized SI limit, or unknown for an uncertain match.
        """
        ...
