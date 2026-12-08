# SPDX-License-Identifier: MIT
"""Regression coverage for read-only ICS calendar snapshots."""

from datetime import datetime, timezone

from controllers.calendar.ics_provider import IcsCalendarProvider

_START = datetime(2026, 12, 1, tzinfo=timezone.utc)
_END = datetime(2026, 12, 3, tzinfo=timezone.utc)
_ICS = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:test-event
DTSTART:20261202T120000Z
DTEND:20261202T130000Z
SUMMARY:Example
END:VEVENT
END:VCALENDAR
"""


def test_ics_snapshot() -> None:
    provider = IcsCalendarProvider("test", lambda: _ICS, tuple, lambda _: None, "Test")
    events = provider.list_events(_START, _END)
    assert len(events) == 1
    assert events[0].account_id == "test"
    assert events[0].calendar_id == "ics"
    assert provider.last_sync_status[0].ok
    assert not provider.capabilities.can_update


def test_incomplete_snapshot_is_failure() -> None:
    provider = IcsCalendarProvider(
        "test", lambda: _ICS.replace("END:VCALENDAR", ""), tuple, lambda _: None, "Test"
    )
    assert provider.list_events(_START, _END) == []
    assert not provider.last_sync_status[0].ok


def test_disabled_source_is_not_read() -> None:
    def fail() -> str:
        raise AssertionError("Disabled source was read")

    provider = IcsCalendarProvider("test", fail, lambda: ("ics",), lambda _: None, "Test")
    assert provider.list_events(_START, _END) == []
    assert provider.last_sync_status[0].disabled
