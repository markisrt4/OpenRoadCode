# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Domain models and contracts for resolving street addresses."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from navigationforge.geospatial import GeoPoint


@dataclass(frozen=True, slots=True)
class GeocodedLocation:
    """A geographic location resolved from a human-readable address."""

    formatted_address: str
    position: GeoPoint

    def __post_init__(self) -> None:
        if not self.formatted_address.strip():
            raise ValueError("formatted_address must not be empty")


class GeocoderIf(Protocol):
    """Resolve a human-readable address to a geographic location."""

    def geocode(self, address: str) -> GeocodedLocation | None:
        """Resolve address, returning None when no suitable match exists."""
        ...
