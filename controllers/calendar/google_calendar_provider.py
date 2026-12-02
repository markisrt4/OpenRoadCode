# SPDX-License-Identifier: MIT
"""Google Calendar API adapter using normalized calendar events."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

from .calendar_models import CalendarCapabilities, CalendarEvent, CalendarSyncStatus
from .calendar_provider_if import CalendarProviderIf
from .oauth_rest import OAuthRestClient

_BASE = "https://www.googleapis.com/calendar/v3"


def _timestamp(value: object) -> datetime:
    if not isinstance(value, dict):
        raise ValueError("Invalid Google event time")
    if "date" in value:
        return datetime.fromisoformat(value["date"]).replace(tzinfo=timezone.utc)
    result = datetime.fromisoformat(value["dateTime"])
    if result.tzinfo is None:
        raise ValueError("Google event time lacks offset")
    return result


class GoogleCalendarProvider(CalendarProviderIf):
    """Read Google calendars with per-calendar synchronization status."""

    def __init__(
        self,
        account_id: str,
        client: OAuthRestClient,
        selection_loader: Callable[[], Collection[str]],
        discovery_listener: Callable[[dict[str, str]], None],
    ) -> None:
        self._account_id = account_id
        self._client = client
        self._selection_loader = selection_loader
        self._discovery_listener = discovery_listener
        self.last_sync_status: list[CalendarSyncStatus] = []

    @property
    def capabilities(self) -> CalendarCapabilities:
        return CalendarCapabilities(can_read=True)

    def _items(self, path: str, parameters: dict[str, str]) -> Iterator[dict[str, object]]:
        seen: set[str] = set()
        for _ in range(1000):
            data = self._client.get(f"{_BASE}/{path}?{urlencode(parameters)}")
            items = data.get("items", [])
            if not isinstance(items, list):
                raise ValueError("Invalid Google calendar response")
            for item in items:
                if not isinstance(item, dict):
                    raise ValueError("Invalid Google calendar item")
                yield item
            token = data.get("nextPageToken")
            if token is None:
                return
            if not isinstance(token, str) or token in seen:
                raise ValueError("Invalid Google pagination token")
            seen.add(token)
            parameters = {**parameters, "pageToken": token}
        raise ValueError("Google calendar pagination limit exceeded")

    def list_events(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        if start.tzinfo is None or end.tzinfo is None or end <= start:
            raise ValueError("Expected timezone-aware, increasing time range")
        self.last_sync_status = []
        calendars: dict[str, str] = {}
        for item in self._items("users/me/calendarList", {"maxResults": "250"}):
            identifier = item.get("id")
            if not isinstance(identifier, str) or not identifier:
                raise ValueError("Invalid Google calendar ID")
            calendars[identifier] = str(item.get("summary", identifier))
        self._discovery_listener(calendars)
        disabled = self._selection_loader()
        events: list[CalendarEvent] = []
        for identifier in calendars:
            if identifier in disabled:
                self.last_sync_status.append(CalendarSyncStatus(identifier, False, disabled=True))
                continue
            snapshot: list[CalendarEvent] = []
            try:
                for item in self._items(
                    f"calendars/{quote(identifier, safe='')}/events",
                    {
                        "timeMin": start.isoformat(),
                        "timeMax": end.isoformat(),
                        "singleEvents": "true",
                        "showDeleted": "false",
                        "maxResults": "2500",
                    },
                ):
                    if item.get("status") == "cancelled":
                        continue
                    event_id = item.get("id")
                    if not isinstance(event_id, str) or not event_id:
                        raise ValueError("Invalid Google event ID")
                    begins = item.get("start")
                    finishes = item.get("end")
                    snapshot.append(
                        CalendarEvent(
                            account_id=self._account_id,
                            calendar_id=identifier,
                            event_id=event_id,
                            title=str(item.get("summary", "")),
                            starts_at=_timestamp(begins),
                            ends_at=_timestamp(finishes),
                            all_day=isinstance(begins, dict) and "date" in begins,
                            location=str(item.get("location", "")),
                        )
                    )
            except (RuntimeError, ValueError, KeyError, TypeError) as error:
                self.last_sync_status.append(
                    CalendarSyncStatus(identifier, False, error=type(error).__name__)
                )
                continue
            events.extend(snapshot)
            self.last_sync_status.append(
                CalendarSyncStatus(identifier, True, event_count=len(snapshot))
            )
        return sorted(events, key=lambda event: (event.starts_at, event.event_id))
