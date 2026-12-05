# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Bandwidth-aware scheduling for request-limited OBD-II links."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Sequence
from enum import Enum

from protocols.obd2.obd_pid_decoder import ObdPidDecoder

TelemetryDecoder = ObdPidDecoder[float | tuple[int, int | None]]


class Obd2PollingProfile(str, Enum):
    BACKGROUND = "background"
    HOME = "home"
    PERFORMANCE = "performance"
    ENGINE = "engine"
    ECU = "ecu"
    TRIP = "trip"


PROFILE_SCHEDULES: dict[Obd2PollingProfile, tuple[str, ...]] = {
    Obd2PollingProfile.BACKGROUND: (
        "trip",
        "standard",
        "trip",
        "rpm",
        "trip",
        "slow",
        "trip",
        "map",
        "standard",
        "trip",
        "slow",
        "trip",
    ),
    Obd2PollingProfile.HOME: (
        "rpm",
        "map",
        "trip",
        "rpm",
        "standard",
        "trip",
        "map",
        "rpm",
        "trip",
        "slow",
        "standard",
        "trip",
    ),
    Obd2PollingProfile.PERFORMANCE: (
        "rpm",
        "vehicle_speed",
        "rpm",
        "map",
        "rpm",
        "performance",
        "vehicle_speed",
        "rpm",
        "map",
        "performance",
        "rpm",
        "standard",
    ),
    Obd2PollingProfile.ENGINE: (
        "rpm",
        "map",
        "engine",
        "rpm",
        "engine",
        "map",
        "engine",
        "rpm",
        "standard",
        "engine",
        "map",
        "slow",
    ),
    Obd2PollingProfile.ECU: (
        "ecu",
        "ecu",
        "map",
        "ecu",
        "standard",
        "ecu",
        "rpm",
        "ecu",
        "ecu",
        "standard",
        "slow",
        "ecu",
    ),
    Obd2PollingProfile.TRIP: (
        "rpm",
        "map",
        "trip",
        "rpm",
        "trip",
        "map",
        "trip",
        "rpm",
        "standard",
        "trip",
        "map",
        "slow",
    ),
}


class Obd2PollScheduler:
    """Choose one supported PID per physical OBD transaction opportunity."""

    def __init__(
        self,
        *,
        rpm: TelemetryDecoder,
        vehicle_speed: TelemetryDecoder,
        manifold_pressure: TelemetryDecoder,
        standard: Sequence[TelemetryDecoder],
        slow: Sequence[TelemetryDecoder],
        performance: Sequence[TelemetryDecoder] = (),
        engine: Sequence[TelemetryDecoder] = (),
        ecu: Sequence[TelemetryDecoder] = (),
        trip: Sequence[TelemetryDecoder] = (),
        supported_pids: set[int] | None,
        profile: Obd2PollingProfile = Obd2PollingProfile.BACKGROUND,
    ) -> None:
        self._rpm = rpm
        self._vehicle_speed = vehicle_speed
        self._map = manifold_pressure
        self._supported_pids = supported_pids
        self._queues = {
            "standard": deque(self._supported(standard)),
            "slow": deque(self._supported(slow)),
            "performance": deque(self._supported(performance)),
            "engine": deque(self._supported(engine)),
            "ecu": deque(self._supported(ecu)),
            "trip": deque(self._supported(trip)),
        }
        self._profile = profile
        self._index = 0

    @property
    def profile(self) -> Obd2PollingProfile:
        return self._profile

    def set_profile(self, profile: Obd2PollingProfile) -> None:
        """Change weighting without discarding per-group round-robin position."""
        if profile == self._profile:
            return
        self._profile = profile
        self._index = 0

    def next_decoder(self) -> TelemetryDecoder | None:
        """Return the next supported decoder for the active profile."""
        schedule = PROFILE_SCHEDULES[self._profile]
        for _ in range(len(schedule)):
            token = schedule[self._index]
            self._index = (self._index + 1) % len(schedule)

            decoder: TelemetryDecoder | None
            if token == "rpm":
                decoder = self._rpm
            elif token == "vehicle_speed":
                decoder = self._vehicle_speed
            elif token == "map":
                decoder = self._map
            else:
                decoder = self._rotate(self._queues[token])

            if decoder is not None and self._is_supported(decoder):
                return decoder
        return None

    def _supported(
        self,
        decoders: Iterable[TelemetryDecoder],
    ) -> tuple[TelemetryDecoder, ...]:
        return tuple(decoder for decoder in decoders if self._is_supported(decoder))

    def _is_supported(self, decoder: TelemetryDecoder) -> bool:
        return self._supported_pids is None or decoder.pid in self._supported_pids

    @staticmethod
    def _rotate(queue: deque[TelemetryDecoder]) -> TelemetryDecoder | None:
        if not queue:
            return None
        decoder = queue[0]
        queue.rotate(-1)
        return decoder
