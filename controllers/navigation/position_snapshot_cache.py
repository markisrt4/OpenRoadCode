# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Persistent serialization for the last valid geographic fix."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from typing import Any

from navigationforge.geospatial import GeoPoint

from common.xdg_paths import openroadcode_cache_dir
from controllers.cache import PersistentCacheIf
from controllers.navigation.navigation_state import PositionState

DEFAULT_POSITION_CACHE_DIRECTORY = openroadcode_cache_dir("position")


class PositionSnapshotCache:
    """Persist and restore the most recent valid position fix."""

    KEY = "position:last-good-fix:v2"
    LEGACY_KEY = "position:last-good-fix:v1"

    def __init__(self, storage: PersistentCacheIf) -> None:
        self._storage = storage

    def load(self) -> PositionState | None:
        """Load the cached fix and mark it as cached.

        @return Cached position or None when absent or invalid.
        """
        for key in (self.KEY, self.LEGACY_KEY):
            data = self._storage.get(key)
            if data is None:
                continue
            try:
                value = json.loads(data.decode("utf-8"))
                return self._decode(value, legacy=key == self.LEGACY_KEY)
            except (KeyError, TypeError, ValueError, OverflowError):
                self._storage.remove(key)
        return None

    def store(self, state: PositionState) -> None:
        """Persist a valid live fix with a versioned SI schema."""
        if state.is_cached or not state.has_fix:
            raise ValueError("only valid live position fixes can be cached")
        value = {
            "schema_version": 2,
            "received_at": state.received_at.astimezone(timezone.utc).isoformat(),
            "latitude_rad": state.latitude_rad,
            "longitude_rad": state.longitude_rad,
            "altitude_m": state.altitude_m,
            "fix_mode": state.fix_mode,
            "accuracy_m": state.accuracy_m,
            "source": state.source,
        }
        self._decode(value)
        self._storage.put(
            self.KEY,
            json.dumps(value, separators=(",", ":"), allow_nan=False).encode("utf-8"),
        )

    @staticmethod
    def _decode(value: Any, *, legacy: bool = False) -> PositionState:
        if not isinstance(value, dict):
            raise ValueError("invalid position snapshot")
        expected = 1 if legacy else 2
        version = value.get("schema_version", expected)
        if type(version) is not int or version != expected:
            raise ValueError("unsupported position snapshot version")
        fix_mode = value["fix_mode"]
        if type(fix_mode) is not int or fix_mode < 2:
            raise ValueError("cached position has no usable fix")
        if legacy:
            point = GeoPoint.from_degrees(
                _finite_float(value["latitude_deg"]), _finite_float(value["longitude_deg"])
            )
        else:
            longitude_rad = _finite_float(value["longitude_rad"])
            if not -math.pi <= longitude_rad <= math.pi:
                raise ValueError("cached longitude is out of range")
            point = GeoPoint(_finite_float(value["latitude_rad"]), longitude_rad)
        return PositionState(
            received_at=datetime.fromisoformat(value["received_at"]).astimezone(timezone.utc),
            latitude_rad=point.latitude_rad,
            longitude_rad=point.longitude_rad,
            altitude_m=_optional_float(value.get("altitude_m")),
            fix_mode=fix_mode,
            accuracy_m=_optional_float(value.get("accuracy_m")),
            source=str(value.get("source") or "unknown"),
            is_cached=True,
        )


def _optional_float(value: Any) -> float | None:
    return None if value is None else _finite_float(value)


def _finite_float(value: Any) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("expected a finite numeric position value")
    return float(value)
