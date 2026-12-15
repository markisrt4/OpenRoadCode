# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Adapt ORC position providers to NavigationForge fix selection."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from math import radians
from time import monotonic

from navigationforge.fallback_position_source import FallbackPositionSource as ForgeFallbackSource
from navigationforge.navigation_state import PositionState as ForgePositionState
from navigationforge.position_source_if import PositionSourceIf as ForgePositionSourceIf
from navigationforge.position_source_if import PositionStateCallback as ForgePositionCallback

from controllers.navigation.navigation_state import PositionState
from controllers.navigation.position_source_if import PositionSourceIf, PositionStateCallback


@dataclass(frozen=True, slots=True, kw_only=True)
class _ArbitrationFix(ForgePositionState):
    """Carry the original snapshot through selection without rounding or dropping fields."""

    original: PositionState


class _PositionProvider(ForgePositionSourceIf):
    """Supply the fix eligibility fields used by NavigationForge."""

    def __init__(self, source: PositionSourceIf) -> None:
        self._source = source

    def start(self, callback: ForgePositionCallback) -> None:
        def report(state: PositionState) -> None:
            latitude, longitude = state.latitude_deg, state.longitude_deg
            callback(
                _ArbitrationFix(
                    original=state,
                    received_at=state.received_at,
                    latitude_rad=radians(latitude) if latitude is not None else None,
                    longitude_rad=radians(longitude) if longitude is not None else None,
                    fix_mode=state.fix_mode,
                    source=state.source,
                    is_cached=state.is_cached,
                )
            )

        self._source.start(report)

    def stop(self) -> None:
        self._source.stop()


class FallbackPositionSource(PositionSourceIf):
    """Select between ORC providers while retaining their original position snapshots."""

    def __init__(
        self,
        primary: PositionSourceIf,
        fallback: PositionSourceIf,
        *,
        freshness_s: float = 10.0,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        """Configure the preferred provider and the fallback freshness window.

        @param self Source being initialized.
        @param primary Preferred live position provider.
        @param fallback Provider used when the primary fix is missing or stale.
        @param freshness_s Seconds for which a primary fix takes precedence.
        @param clock Monotonic clock returning seconds.
        """
        if primary is fallback:
            raise ValueError("Primary and fallback must be distinct position sources")
        self._selection = ForgeFallbackSource(
            _PositionProvider(primary),
            _PositionProvider(fallback),
            freshness_s=freshness_s,
            clock=clock,
        )

    def start(self, callback: PositionStateCallback) -> None:
        """Start both providers and deliver selected ORC snapshots.

        @param self Source receiving the call.
        @param callback Consumer invoked serially on provider threads.
        """

        def deliver(state: ForgePositionState) -> None:
            assert isinstance(state, _ArbitrationFix)
            callback(state.original)

        self._selection.start(deliver)

    def stop(self) -> None:
        """Stop both providers and invalidate queued reports.

        @param self Source receiving the call.
        """
        self._selection.stop()
