# SPDX-License-Identifier: MIT
"""Read-only iCalendar snapshots using the shared recurrence parser."""

from __future__ import annotations

from collections.abc import Callable, Collection
from datetime import datetime

from .calendar_models import CalendarCapabilities, CalendarEvent, CalendarSyncStatus
from .calendar_provider_if import CalendarProviderIf
from .icalendar_parser import parse_icalendar_events


class IcsCalendarProvider(CalendarProviderIf):
    """Read a complete calendar snapshot from an injected source."""

    def __init__(
        self,
        account_id: str,
        read_source: Callable[[], str],
        selection_loader: Callable[[], Collection[str]],
        discovery_listener: Callable[[dict[str, str]], None],
        name: str,
    ) -> None:
        self._account_id = account_id
        self._read_source = read_source
        self._selection_loader = selection_loader
        self._discovery_listener = discovery_listener
        self._name = name
        self.last_sync_status: list[CalendarSyncStatus] = []

    @property
    def capabilities(self) -> CalendarCapabilities:
        return CalendarCapabilities(can_read=True)

    def list_events(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        if start.tzinfo is None or end.tzinfo is None or end <= start:
            raise ValueError("Expected timezone-aware, increasing time range")
        self.last_sync_status = []
        calendar_id = "ics"
        self._discovery_listener({calendar_id: self._name})
        if calendar_id in self._selection_loader():
            self.last_sync_status.append(CalendarSyncStatus(calendar_id, False, disabled=True))
            return []
        try:
            raw = self._read_source()
            lines = raw.strip().splitlines()
            if (
                not lines
                or lines[0] != "BEGIN:VCALENDAR"
                or lines[-1] != "END:VCALENDAR"
                or lines.count("BEGIN:VEVENT") != lines.count("END:VEVENT")
            ):
                raise ValueError("Incomplete calendar snapshot")
            events = parse_icalendar_events(raw, self._account_id, calendar_id, start, end)
        except (OSError, ValueError, KeyError, OverflowError, RuntimeError) as error:
            self.last_sync_status.append(
                CalendarSyncStatus(calendar_id, False, error=type(error).__name__)
            )
            return []
        events = [event for event in events if event.starts_at < end and event.ends_at > start]
        self.last_sync_status.append(
            CalendarSyncStatus(calendar_id, True, resource_count=1, event_count=len(events))
        )
        return sorted(events, key=lambda event: (event.starts_at, event.event_id))
