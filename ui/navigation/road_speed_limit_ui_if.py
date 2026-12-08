# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Immutable mapped road limits in SI units and their presentation contract."""

import math
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class RoadSpeedLimitState:
    """A mapped legal limit; missing or uncertain map data stays unknown."""

    limit_mps: float | None = None
    road_name: str = ""

    def __post_init__(self) -> None:
        value = self.limit_mps
        if value is not None and (
            isinstance(value, bool) or not math.isfinite(value) or value <= 0
        ):
            raise ValueError("Road limit must be finite and positive")


class RoadSpeedLimitUiIf(Protocol):
    def set_road_speed_limit(self, state: RoadSpeedLimitState) -> None:
        """Replace the mapped limit, using an empty state for unknown matches.

        @param state Immutable road limit in metres per second and road name.
        """
        ...
