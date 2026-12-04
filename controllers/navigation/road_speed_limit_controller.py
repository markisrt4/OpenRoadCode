# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Bounded road matching with GPS freshness and stale-result retirement."""

import math
from collections import deque
from collections.abc import Callable
from time import monotonic, time

from controllers.navigation.road_speed_limit_provider_if import RoadLimitProvider
from ui.navigation.location_sharing_if import LocationSnapshot
from ui.navigation.map_ui_if import GeoPoint
from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitState, RoadSpeedLimitUiIf
from ui.ui_dispatcher_if import UiDispatcherIf

MAX_AGE_S = 8.0


def distance_m(a: GeoPoint, b: GeoPoint) -> float:
    x = (a.longitude_rad - b.longitude_rad) * math.cos((a.latitude_rad + b.latitude_rad) / 2)
    return math.hypot(a.latitude_rad - b.latitude_rad, x) * 6_371_000


class RoadSpeedLimitController:
    """Own road-limit state on the UI thread; only lookups run in workers."""

    def __init__(
        self,
        provider: RoadLimitProvider,
        ui: RoadSpeedLimitUiIf,
        dispatcher: UiDispatcherIf,
        run_work: Callable[[Callable[[], None]], None],
        clock: Callable[[], float] = monotonic,
        wall_clock: Callable[[], float] = time,
    ) -> None:
        self._provider, self._ui, self._dispatcher = provider, ui, dispatcher
        self._run_work, self._clock, self._wall_clock = run_work, clock, wall_clock
        self._trace: deque[GeoPoint] = deque(maxlen=8)
        self._last_fix = -math.inf
        self._last_sample = -math.inf
        self._last_lookup = -math.inf
        self._matched_at = -math.inf
        self._matched_position: GeoPoint | None = None
        self._pending = False
        self._closed = False
        self._generation = 0
        self._timer: object | None = None

    def start(self) -> None:
        if not self._closed and self._timer is None:
            self._tick()

    def update_location(self, snapshot: LocationSnapshot) -> None:
        """Accept live SI GPS snapshots after composition dispatches to the UI."""
        if self._closed:
            return
        sampled = snapshot.sampled_at_s
        accuracy = snapshot.accuracy_m
        point = snapshot.point
        if (
            snapshot.is_cached
            or sampled is None
            or not math.isfinite(sampled)
            or not -2 <= self._wall_clock() - sampled <= MAX_AGE_S
            or accuracy is None
            or not math.isfinite(accuracy)
            or not 0 <= accuracy <= 25
            or point is None
            or not all(math.isfinite(x) for x in (point.latitude_rad, point.longitude_rad))
            or abs(point.latitude_rad) > math.pi / 2
            or abs(point.longitude_rad) > math.pi
        ):
            self._clear()
            return
        if sampled <= self._last_sample:
            return
        self._last_sample = sampled
        now = self._clock()
        if now - self._last_fix > MAX_AGE_S or (
            self._trace and distance_m(self._trace[-1], point) > 500
        ):
            self._clear()
        self._last_fix = now
        if not self._trace or distance_m(self._trace[-1], point) >= 3:
            self._trace.append(point)
        if self._matched_position is not None and distance_m(self._matched_position, point) > 40:
            self._ui.set_road_speed_limit(RoadSpeedLimitState())
            self._matched_position = None
        if len(self._trace) < 2 or self._pending or now - self._last_lookup < 2:
            return
        trace, generation = tuple(self._trace), self._generation
        self._last_lookup, self._pending = now, True

        def work() -> None:
            if self._closed:
                return
            try:
                result = self._provider.lookup(trace)
            except Exception:
                result = RoadSpeedLimitState()

            def deliver() -> None:
                self._pending = False
                if self._closed or generation != self._generation:
                    return
                if (
                    self._clock() - self._last_fix > MAX_AGE_S
                    or self._wall_clock() - self._last_sample > MAX_AGE_S
                    or not self._trace
                    or distance_m(trace[-1], self._trace[-1]) > 40
                ):
                    self._clear()
                    return
                self._matched_at = self._clock()
                self._matched_position = trace[-1]
                self._ui.set_road_speed_limit(result)

            self._dispatcher.dispatch_ui(deliver)

        try:
            self._run_work(work)
        except RuntimeError:
            self._pending = False
            self._clear()

    def _clear(self) -> None:
        self._generation += 1
        self._trace.clear()
        self._matched_position = None
        self._matched_at = -math.inf
        self._ui.set_road_speed_limit(RoadSpeedLimitState())

    def _tick(self) -> None:
        if self._closed:
            return
        now = self._clock()
        if now - self._last_fix > MAX_AGE_S or self._wall_clock() - self._last_sample > MAX_AGE_S:
            self._clear()
        elif now - self._matched_at > MAX_AGE_S:
            self._ui.set_road_speed_limit(RoadSpeedLimitState())
        self._timer = self._dispatcher.schedule_ui_callback(1000, self._tick)

    def close(self) -> None:
        """Retire callbacks before composition closes the UI and worker."""
        if self._closed:
            return
        self._closed = True
        self._generation += 1
        if self._timer is not None:
            self._dispatcher.cancel_ui_callback(self._timer)
            self._timer = None
