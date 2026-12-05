# SPDX-License-Identifier: MIT
"""Microsoft Graph calendar view adapter."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

from .calendar_models import CalendarCapabilities, CalendarEvent, CalendarSyncStatus
from .calendar_provider_if import CalendarProviderIf
from .oauth_rest import OAuthRestClient

_BASE = "https://graph.microsoft.com/v1.0"


def _timestamp(value: object) -> datetime:
    if not isinstance(value, dict):
        raise ValueError("Invalid Graph event time")
    raw = value.get("dateTime")
    if not isinstance(raw, str):
        raise ValueError("Invalid Graph timestamp")
    result = datetime.fromisoformat(raw)
    if result.tzinfo is None:
        if value.get("timeZone") != "UTC":
            raise ValueError("Unsupported Graph timezone")
        result = result.replace(tzinfo=timezone.utc)
    return result


class MicrosoftCalendarProvider(CalendarProviderIf):
    """Read expanded calendar views with independent calendar failure status."""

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

    def _items(self, url: str) -> Iterator[dict[str, object]]:
        seen: set[str] = set()
        for _ in range(1000):
            if url in seen:
                raise ValueError("Graph pagination loop")
            seen.add(url)
            data = self._client.get(url)
            items = data.get("value")
            if not isinstance(items, list):
                raise ValueError("Invalid Graph collection")
            for item in items:
                if not isinstance(item, dict):
                    raise ValueError("Invalid Graph item")
                yield item
            next_url = data.get("@odata.nextLink")
            if next_url is None:
                return
            if not isinstance(next_url, str):
                raise ValueError("Invalid Graph pagination link")
            url = next_url
        raise ValueError("Graph pagination limit exceeded")

    def list_events(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        if start.tzinfo is None or end.tzinfo is None or end <= start:
            raise ValueError("Expected timezone-aware, increasing time range")
        self.last_sync_status = []
        calendars: dict[str, str] = {}
        for item in self._items(f"{_BASE}/me/calendars"):
            identifier = item.get("id")
            if not isinstance(identifier, str) or not identifier:
                raise ValueError("Invalid Graph calendar ID")
            calendars[identifier] = str(item.get("name", identifier))
        self._discovery_listener(calendars)
        disabled = self._selection_loader()
        events: list[CalendarEvent] = []
        query = urlencode({"startDateTime": start.isoformat(), "endDateTime": end.isoformat()})
        for identifier in calendars:
            if identifier in disabled:
                self.last_sync_status.append(CalendarSyncStatus(identifier, False, disabled=True))
                continue
            snapshot: list[CalendarEvent] = []
            try:
                for item in self._items(
                    f"{_BASE}/me/calendars/{quote(identifier, safe='')}/calendarView?{query}"
                ):
                    if item.get("isCancelled") is True:
                        continue
                    event_id = item.get("id")
                    if not isinstance(event_id, str) or not event_id:
                        raise ValueError("Invalid Graph event ID")
                    location = item.get("location")
                    snapshot.append(
                        CalendarEvent(
                            account_id=self._account_id,
                            calendar_id=identifier,
                            event_id=event_id,
                            title=str(item.get("subject", "")),
                            starts_at=_timestamp(item.get("start")),
                            ends_at=_timestamp(item.get("end")),
                            all_day=item.get("isAllDay") is True,
                            location=str(location.get("displayName", ""))
                            if isinstance(location, dict)
                            else "",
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
