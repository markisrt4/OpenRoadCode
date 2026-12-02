# SPDX-License-Identifier: MIT
"""Construct calendar providers without exposing credentials to consumers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from security.secret_manager_if import SecretManagerIf

from .caldav_adapter import CalDavAdapter
from .caldav_provider import CalDavCalendarProvider
from .calendar_accounts import CalendarAccount
from .calendar_selection import load_disabled_calendar_ids, save_calendar_catalog
from .google_calendar_provider import GoogleCalendarProvider
from .ics_provider import IcsCalendarProvider
from .ics_source import read_ics_source
from .microsoft_calendar_provider import MicrosoftCalendarProvider
from .oauth_accounts import create_oauth_client


@dataclass(frozen=True)
class CalendarAccountPaths:
    """Independent metadata paths for a configured account."""

    root: Path
    account: CalendarAccount

    @property
    def selection(self) -> Path:
        return self.root / self.account.account_id / "selection.json"

    @property
    def catalog(self) -> Path:
        return self.root / self.account.account_id / "catalog.json"

    @property
    def health(self) -> Path:
        return self.root / self.account.account_id / "health.json"


def create_calendar_provider(
    account: CalendarAccount,
    paths: CalendarAccountPaths,
    secrets: SecretManagerIf,
    *,
    timeout_seconds: float = 30,
    save_secret: Callable[[str, str], None] | None = None,
) -> (
    CalDavCalendarProvider
    | IcsCalendarProvider
    | GoogleCalendarProvider
    | MicrosoftCalendarProvider
):
    """Build the read-only provider for a configured calendar account."""
    if paths.account != account:
        raise ValueError("Calendar metadata paths must belong to the account")
    if account.provider in {"google", "microsoft"}:
        if save_secret is None:
            raise ValueError("OAuth accounts require writable secret storage")
        client = create_oauth_client(account.provider, account.account_id, secrets, save_secret)
        provider_class = (
            GoogleCalendarProvider if account.provider == "google" else MicrosoftCalendarProvider
        )
        return provider_class(
            account.account_id,
            client,
            lambda: load_disabled_calendar_ids(paths.selection),
            lambda calendars: save_calendar_catalog(paths.catalog, calendars),
        )
    if account.provider == "ics":
        return IcsCalendarProvider(
            account.account_id,
            lambda: read_ics_source(
                secrets.require_secret(account.subscription_secret)
                if account.url == "secret"
                else account.url,
                timeout_seconds,
            ),
            lambda: load_disabled_calendar_ids(paths.selection),
            lambda calendars: save_calendar_catalog(paths.catalog, calendars),
            account.username,
        )
    adapter = CalDavAdapter(
        account.url,
        account.username,
        secrets,
        account.password_secret,
        timeout_seconds=timeout_seconds,
    )
    return CalDavCalendarProvider(
        account.account_id,
        adapter,
        selection_loader=lambda: load_disabled_calendar_ids(paths.selection),
        discovery_listener=lambda calendars: save_calendar_catalog(
            paths.catalog,
            {calendar.href: calendar.display_name for calendar in calendars},
        ),
    )
