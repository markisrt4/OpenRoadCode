# SPDX-License-Identifier: MIT
"""Native aircraft selection events, queued for UI-thread consumption."""

import re
from collections.abc import Callable
from queue import Empty, SimpleQueue
from threading import Thread

from messaging.zeromq.subscriber import ZeroMqSubscriber

AIRCRAFT_SELECTED_TOPIC = "map.aircraft.selected"


def decode_aircraft_selection(payload: object) -> str | None:
    """Validate a native aircraft identity."""
    if not isinstance(payload, dict):
        return None
    icao = payload.get("icao")
    if isinstance(icao, str) and re.fullmatch(r"[0-9a-fA-F]{6}", icao):
        return icao.upper()
    return None


class MapAircraftSelectionSource:
    """Receive aircraft hits without invoking presentation from a worker thread."""

    def __init__(
        self,
        subscriber: ZeroMqSubscriber | None = None,
        *,
        secondary: Callable[[], str | None] | None = None,
    ) -> None:
        self._secondary = secondary
        self._subscriber = subscriber or ZeroMqSubscriber()
        self._subscriber.subscribe(AIRCRAFT_SELECTED_TOPIC)
        self._queue: SimpleQueue[str] = SimpleQueue()
        Thread(target=self._receive, name="map-aircraft-selection", daemon=True).start()

    def poll(self) -> str | None:
        """Return a pending aircraft identity."""
        try:
            return self._queue.get_nowait()
        except Empty:
            return self._secondary() if self._secondary is not None else None

    def close(self) -> None:
        """Release the native event subscriber."""
        self._subscriber.close()

    def _receive(self) -> None:
        while True:
            try:
                topic, payload = self._subscriber.receive()
            except RuntimeError:
                return
            except ValueError:
                continue
            if topic == AIRCRAFT_SELECTED_TOPIC:
                icao = decode_aircraft_selection(payload)
                if icao is not None:
                    self._queue.put(icao)
