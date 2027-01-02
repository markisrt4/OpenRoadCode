# SPDX-License-Identifier: MIT
"""Regression tests for native ADS-B snapshot consumption."""

from unittest.mock import Mock

import pytest

from controllers.adsb.live_snapshot import LiveAircraftSnapshots


def _payload(publisher="first", sequence=1, running=True):
    return {
        "schema_version": 1,
        "publisher_id": publisher,
        "sequence": sequence,
        "running": running,
        "aircraft": [
            {
                "icao": "40621d",
                "latitude": 42.0,
                "longitude": -83.0,
                "altitude_ft": 10000,
                "speed_kt": 200,
            }
        ],
    }


def test_snapshot_order_and_restart():
    publish = Mock()
    consumer = LiveAircraftSnapshots(publish)
    assert consumer.accept(_payload())
    point = publish.call_args.args[0][0]
    assert point.icao == "40621D"
    assert point.position.altitude_m == pytest.approx(3048)
    assert point.speed_m_s == pytest.approx(200 * 1852 / 3600)
    assert not consumer.accept(_payload())
    assert consumer.accept(_payload(sequence=2))
    assert consumer.accept(_payload(publisher="second"))
    assert not consumer.accept(_payload(sequence=3))
    assert publish.call_count == 3


def test_snapshot_timeout_and_stop():
    clock = Mock(return_value=10.0)
    publish = Mock()
    consumer = LiveAircraftSnapshots(publish, clock=clock)
    assert consumer.accept(_payload())
    clock.return_value = 14.0
    assert not consumer.expire()
    clock.return_value = 15.0
    assert consumer.expire()
    publish.assert_called_with(())
    assert not consumer.expire()
    assert consumer.accept(_payload(sequence=2))
    assert consumer.accept(_payload(sequence=3, running=False))
    publish.assert_called_with(())
    assert not consumer.expire()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", 2),
        ("sequence", True),
        ("sequence", 0),
        ("publisher_id", ""),
        ("running", "yes"),
        ("aircraft", [None]),
        ("aircraft", [{"icao": "invalid"}]),
    ],
)
def test_invalid_snapshot(field, value):
    publish = Mock()
    consumer = LiveAircraftSnapshots(publish)
    payload = _payload()
    payload[field] = value
    assert not consumer.accept(payload)
    publish.assert_not_called()
    assert consumer.accept(_payload())


def test_disconnect_clears_without_replaying_old_snapshot():
    publish = Mock()
    consumer = LiveAircraftSnapshots(publish)
    assert consumer.accept(_payload())
    consumer.disconnect()
    publish.assert_called_with(())
    assert not consumer.accept(_payload())
    assert consumer.accept(_payload(sequence=2))


def test_stale_and_simulated_metadata_use_publisher_clock():
    publish = Mock()
    consumer = LiveAircraftSnapshots(publish)
    payload = _payload(publisher="simulation-session")
    payload["received_at"] = 100
    payload["aircraft"][0]["last_seen"] = 80
    assert consumer.accept(payload)
    point = publish.call_args.args[0][0]
    assert point.simulated and point.stale

    live = _payload(publisher="rf")
    live["received_at"] = 5000
    live["aircraft"][0]["last_seen"] = 4999
    assert consumer.accept(live)
    point = publish.call_args.args[0][0]
    assert not point.simulated and not point.stale
