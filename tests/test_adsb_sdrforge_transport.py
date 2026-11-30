# SPDX-License-Identifier: MIT
"""Regression coverage for SDRForge ADS-B transport."""

import json
from unittest.mock import Mock

import pytest

from controllers.adsb.sdrforge_transport import (
    SdrForgeAdsbTransport,
    decode_adsb_message,
)


def test_decode_adsb_wire_message():
    payload = {"schema_version": 1, "publisher_id": "test", "sequence": 1}
    message = b"adsb.snapshot " + json.dumps(
        {"schema_version": 1, "payload": payload}
    ).encode()
    assert decode_adsb_message(message) == payload
    assert decode_adsb_message(b"spectrum {}") is None


@pytest.mark.parametrize(
    "message",
    [
        b"adsb.snapshot invalid",
        b'adsb.snapshot {"schema_version":2,"payload":{}}',
        b'adsb.snapshot {"schema_version":1,"payload":[]}',
    ],
)
def test_invalid_wire_message(message):
    with pytest.raises(ValueError):
        decode_adsb_message(message)


def test_transport_coalesces_on_consumer_thread():
    transport = SdrForgeAdsbTransport()
    consumer = Mock()
    transport._offer({"sequence": 1})
    transport._offer({"sequence": 2})
    consumer.accept.assert_not_called()
    transport.drain(consumer)
    consumer.accept.assert_called_once_with({"sequence": 2})
    transport.drain(consumer)
    consumer.accept.assert_called_once()
    assert consumer.expire.call_count == 2


def test_stop_discards_pending_snapshot():
    transport = SdrForgeAdsbTransport()
    consumer = Mock()
    transport._offer({"sequence": 1})
    transport.stop()
    transport.drain(consumer)
    consumer.accept.assert_not_called()
