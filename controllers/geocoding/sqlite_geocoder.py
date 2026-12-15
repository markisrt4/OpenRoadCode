# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Adapt NavigationForge exact SQLite results to the ORC geocoding contract."""

from __future__ import annotations

from math import degrees
from pathlib import Path

from navigationforge.sqlite_geocoder import SqliteGeocoder as ForgeSqliteGeocoder

from controllers.navigation.geocoding import GeocodedLocation


class SqliteGeocoder:
    """Resolve exact street addresses and place names using the deployed search index."""

    def __init__(self, database: str | Path) -> None:
        """Configure the search index without opening it.

        @param self Geocoder being initialized.
        @param database Path to the deployed SQLite search index.
        """
        self._geocoder = ForgeSqliteGeocoder(database)

    def geocode(self, address: str) -> GeocodedLocation | None:
        """Resolve an exact match and return its coordinates in degrees.

        @param self Geocoder receiving the query.
        @param address Street address or exact place name.
        @return Resolved ORC location, or None if no row matches.
        """
        result = self._geocoder.geocode(address)
        if result is None:
            return None
        return GeocodedLocation(
            formatted_address=result.formatted_address,
            latitude_deg=degrees(result.position.latitude_rad),
            longitude_deg=degrees(result.position.longitude_rad),
        )
