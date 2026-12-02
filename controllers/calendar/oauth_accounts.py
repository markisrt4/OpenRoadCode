# SPDX-License-Identifier: MIT
"""OAuth application settings and account-specific token construction."""

from collections.abc import Callable
from dataclasses import dataclass

from security.secret_manager_if import SecretManagerIf

from .oauth_exchange import refresh_access_token
from .oauth_rest import OAuthRestClient
from .oauth_tokens import OAuthTokenManager


@dataclass(frozen=True)
class OAuthSettings:
    """Public provider endpoint configuration."""

    authorization: str
    token: str
    origin: str
    scope: str


SETTINGS = {
    "google": OAuthSettings(
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "https://www.googleapis.com",
        "https://www.googleapis.com/auth/calendar.readonly",
    ),
    "microsoft": OAuthSettings(
        "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "https://graph.microsoft.com",
        "offline_access Calendars.Read",
    ),
}


def create_oauth_client(
    provider: str,
    account_id: str,
    secrets: SecretManagerIf,
    save_secret: Callable[[str, str], None],
) -> OAuthRestClient:
    """Construct a lazy authenticated client with persistent token rotation."""
    settings = SETTINGS[provider]
    prefix = f"CALENDAR_{account_id.upper()}_"
    refresh_name = prefix + "REFRESH_TOKEN"
    manager = OAuthTokenManager(
        lambda: refresh_access_token(
            settings.token,
            secrets.require_secret(prefix + "CLIENT_ID"),
            lambda: secrets.require_secret(refresh_name),
            lambda value: save_secret(refresh_name, value),
            client_secret=secrets.get_secret(prefix + "CLIENT_SECRET"),
        )
    )
    return OAuthRestClient(settings.origin, manager)
