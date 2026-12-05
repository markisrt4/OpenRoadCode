# SPDX-License-Identifier: MIT
"""Provider-independent calendar mutation contract."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .calendar_models import CalendarCapabilities, CalendarEvent


@dataclass(frozen=True)
class EventRevision:
    """Bind a remote revision to the event being edited."""

    event: CalendarEvent
    revision: str

    def __post_init__(self) -> None:
        if not self.revision.strip():
            raise ValueError("A remote revision is required")


class CalendarConflictError(RuntimeError):
    """The remote event changed since it was read."""


class CalendarWriter(Protocol):
    """Contract for providers supporting conditional mutations."""

    @property
    def capabilities(self) -> CalendarCapabilities:
        """Return supported operations."""
        ...

    def create_event(self, event: CalendarEvent) -> EventRevision:
        """Create an event and return its authoritative revision."""
        ...

    def update_event(self, event: CalendarEvent, revision: str) -> EventRevision:
        """Update only when the remote revision matches."""
        ...

    def delete_event(self, event: CalendarEvent, revision: str) -> None:
        """Delete only when the remote revision matches."""
        ...


class CalendarEditor:
    """Enforce capabilities, identity and confirmation before mutations."""

    def __init__(self, account_id: str, writer: CalendarWriter) -> None:
        self._account_id = account_id
        self._writer = writer

    def _validate(self, event: CalendarEvent) -> None:
        if event.account_id != self._account_id:
            raise ValueError("Calendar account mismatch")

    def create(self, event: CalendarEvent) -> EventRevision:
        """Create an event on a writable account."""
        self._validate(event)
        if not self._writer.capabilities.can_create:
            raise PermissionError("Calendar does not support creation")
        return self._writer.create_event(event)

    def update(self, original: EventRevision, event: CalendarEvent) -> EventRevision:
        """Update an existing event without changing its identity."""
        self._validate(event)
        previous = original.event
        if (
            previous.account_id,
            previous.calendar_id,
            previous.event_id,
            previous.recurrence_id,
        ) != (event.account_id, event.calendar_id, event.event_id, event.recurrence_id):
            raise ValueError("Calendar event identity mismatch")
        if not self._writer.capabilities.can_update:
            raise PermissionError("Calendar does not support updates")
        return self._writer.update_event(event, original.revision)

    def delete(self, original: EventRevision, *, confirmed: bool = False) -> None:
        """Delete an event only after explicit confirmation."""
        self._validate(original.event)
        if not confirmed:
            raise PermissionError("Calendar deletion requires confirmation")
        if not self._writer.capabilities.can_delete:
            raise PermissionError("Calendar does not support deletion")
        self._writer.delete_event(original.event, original.revision)
