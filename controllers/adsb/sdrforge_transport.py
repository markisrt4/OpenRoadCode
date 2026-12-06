# SPDX-License-Identifier: MIT
"""!
@brief Receive native SDRForge aircraft telemetry outside the UI thread.
"""

import json
import logging
from threading import Event, Lock, Thread
from urllib.request import urlopen

import zmq

from controllers.adsb.live_snapshot import LiveAircraftSnapshots

_LOG = logging.getLogger(__name__)


def decode_adsb_message(message: bytes) -> dict[str, object] | None:
    """Decode the SDRForge single-frame topic and JSON envelope."""
    topic, separator, encoded = message.partition(b" ")
    if not separator or topic != b"adsb.snapshot":
        return None
    envelope = json.loads(encoded)
    if not isinstance(envelope, dict) or envelope.get("schema_version") != 1:
        raise ValueError("Invalid ADS-B telemetry envelope")
    payload = envelope.get("payload")
    if not isinstance(payload, dict):
        raise ValueError("Invalid ADS-B telemetry payload")
    return {**payload, "schema_version": 1}


class SdrForgeAdsbTransport:
    """Receive full snapshots and coalesce updates for the UI owner thread."""

    def __init__(
        self,
        *,
        endpoint: str = "tcp://127.0.0.1:5575",
        rest_url: str = "http://127.0.0.1:5574",
    ) -> None:
        self._endpoint = endpoint
        self._rest_url = rest_url.rstrip("/")
        self._lock = Lock()
        self._pending: dict[str, object] | None = None
        self._stop = Event()
        self._thread: Thread | None = None

    def start(self) -> None:
        """Start the transport worker."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        with self._lock:
            self._pending = None
        self._thread = Thread(target=self._run, name="sdrforge-adsb", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the transport worker and discard pending data."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
            if self._thread.is_alive():
                raise RuntimeError("ADS-B subscriber did not stop")
        self._thread = None
        with self._lock:
            self._pending = None

    def drain(self, consumer: LiveAircraftSnapshots) -> None:
        """Apply the latest pending snapshot on the UI owner thread."""
        with self._lock:
            payload = self._pending
            self._pending = None
        if payload is not None:
            consumer.accept(payload)
        consumer.expire()

    def _offer(self, payload: dict[str, object]) -> None:
        with self._lock:
            previous = self._pending
            if previous is not None and previous.get("publisher_id") == payload.get("publisher_id"):
                old_sequence = previous.get("sequence")
                new_sequence = payload.get("sequence")
                if isinstance(old_sequence, int) and isinstance(new_sequence, int):
                    if new_sequence <= old_sequence:
                        return
            self._pending = payload

    def _recover(self) -> None:
        try:
            with urlopen(self._rest_url + "/v1/adsb/aircraft", timeout=1) as response:
                payload = json.load(response)
            if isinstance(payload, dict) and "publisher_id" in payload:
                self._offer(payload)
        except (OSError, ValueError):
            _LOG.debug("ADS-B REST snapshot unavailable")

    def _run(self) -> None:
        socket: zmq.Socket[bytes] = zmq.Context.instance().socket(zmq.SUB)
        try:
            socket.setsockopt(zmq.SUBSCRIBE, b"adsb.snapshot ")
            socket.setsockopt(zmq.RCVHWM, 8)
            socket.setsockopt(zmq.RCVTIMEO, 200)
            socket.setsockopt(zmq.LINGER, 0)
            socket.connect(self._endpoint)
            self._recover()
            while not self._stop.is_set():
                try:
                    message = socket.recv()
                except zmq.Again:
                    continue
                try:
                    payload = decode_adsb_message(message)
                except (ValueError, UnicodeError):
                    continue
                if payload is not None:
                    self._offer(payload)
        except zmq.ZMQError:
            _LOG.exception("ADS-B telemetry transport failed")
        finally:
            socket.close()
