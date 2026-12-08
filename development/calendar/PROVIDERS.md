# Calendar provider MVP

OpenRoadCode supports read-only calendar aggregation with independent account
synchronization and offline caching. Native mutations are deferred.

## Provider status

- Generic CalDAV and Proton through the unofficial Carbonate bridge reuse the
  existing integration. Nextcloud, iCloud and Fastmail are compatibility targets,
  not certified integrations.
- ICS supports absolute local file paths and HTTPS subscriptions. Private
  subscription URLs belong in the secret manager, not account metadata.
- Google Calendar and Microsoft Graph are experimental until live account
  acceptance is completed. No OAuth application credentials are bundled.

## Configuration

Run `bash scripts/installers/configure_calendar.sh` from the repository root.
Choose account management, then add an account. For OAuth, register your own
application with the provider and configure a desktop/loopback redirect URI
`http://127.0.0.1:8768/callback`. Google uses calendar.readonly and offline
access; Microsoft uses delegated Calendars.Read and offline_access. Application
registration policies may require additional configuration or consent.

Use a browser on the same host as the registration process. Supply the client
ID and, if required, the client secret. Registration probes calendar access
before saving account metadata. Restart synchronization through service
management after adding an account. For expired or revoked authorization,
remove the account and register again; account removal does not erase secrets.

## Contributor integration

Implement CalendarProviderIf in controllers/calendar. Return normalized
CalendarEvent instances with timezone-aware timestamps, exclusive end times,
and stable account/calendar/event identities. Advertise read-only capabilities.
Expose last_sync_status with one CalendarSyncStatus per discovered calendar.
Do not mark a partially retrieved calendar successful: the sync worker replaces
cached windows only for successful calendars. Respect disabled calendar IDs and
publish the discovered catalog through the factory callbacks.

Wire the provider into calendar_accounts.py and calendar_provider_factory.py.
Keep network access and credentials outside presentation code. Use the existing
secret manager and bounded transport, never log event details or credentials,
and reject cross-origin pagination or redirects. Test with mocked transports
before attempting live accounts.

CalendarEditor and CalendarWriter in calendar_editing.py are extension points,
not enabled functionality. Future writes must implement remote revision checks,
explicit deletion confirmation and safe recurrence handling.

## Validation

Run ruff check, ruff format --check, python -m pytest, and the repository
quality gate (python ci/quality_gate.py). Live OAuth consent, provider-specific
CalDAV behavior and Raspberry Pi UI acceptance require separate testing.
