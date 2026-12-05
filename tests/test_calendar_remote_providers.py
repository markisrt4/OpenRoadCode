# SPDX-License-Identifier: MIT
"""Hardware-free remote calendar provider regression tests."""

from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from controllers.calendar.google_calendar_provider import GoogleCalendarProvider
from controllers.calendar.microsoft_calendar_provider import MicrosoftCalendarProvider
from controllers.calendar.oauth_rest import OAuthRestClient


@pytest.mark.parametrize("google", [True, False])
@pytest.mark.parametrize("fail", [True, False])
def test_remote_snapshot(google: bool, fail: bool) -> None:
    client = Mock(spec=OAuthRestClient)
    catalog = Mock()
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = datetime(2026, 1, 3, tzinfo=timezone.utc)
    if google:
        provider = GoogleCalendarProvider("test", client, lambda: (), catalog)
        pages = [
            {"items": [{"id": "one", "summary": "Calendar"}], "nextPageToken": "next"},
            {"items": [{"id": "two", "summary": "Other"}]},
            {
                "items": [
                    {
                        "id": "event",
                        "summary": "Meeting",
                        "start": {"date": "2026-01-01"},
                        "end": {"date": "2026-01-02"},
                    }
                ]
            },
        ]
        empty = {"items": []}
    else:
        provider = MicrosoftCalendarProvider("test", client, lambda: (), catalog)
        pages = [
            {
                "value": [{"id": "one", "name": "Calendar"}],
                "@odata.nextLink": "https://graph.microsoft.com/v1.0/me/calendars?page=2",
            },
            {"value": [{"id": "two", "name": "Other"}]},
            {
                "value": [
                    {
                        "id": "event",
                        "subject": "Meeting",
                        "isAllDay": True,
                        "start": {"dateTime": "2026-01-01T00:00:00", "timeZone": "UTC"},
                        "end": {"dateTime": "2026-01-02T00:00:00", "timeZone": "UTC"},
                    }
                ]
            },
        ]
        empty = {"value": []}
    client.get.side_effect = [*pages, RuntimeError("unavailable") if fail else empty]
    events = provider.list_events(start, end)
    assert len(events) == 1
    assert events[0].all_day
    assert events[0].starts_at == start
    assert events[0].title == "Meeting"
    assert not provider.capabilities.can_update
    catalog.assert_called_once_with({"one": "Calendar", "two": "Other"})
    assert [status.ok for status in provider.last_sync_status] == [True, not fail]
