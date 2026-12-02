# SPDX-License-Identifier: MIT
"""Provider-independent OAuth access token lifecycle."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic


@dataclass(frozen=True)
class OAuthToken:
    """Access token and lifetime returned by a token endpoint."""

    access_token: str = field(repr=False)
    expires_in: int
    refresh_token: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not self.access_token or self.expires_in <= 0:
            raise ValueError("Invalid OAuth token response")


class OAuthTokenManager:
    """Serialize token refresh and reuse unexpired access tokens."""

    def __init__(
        self,
        refresh: Callable[[], OAuthToken],
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._refresh = refresh
        self._clock = clock
        self._lock = Lock()
        self._token: OAuthToken | None = None
        self._expires_at = 0.0

    def access_token(self) -> str:
        """Return an access token, refreshing before expiration."""
        with self._lock:
            if self._token is None or self._clock() >= self._expires_at:
                started = self._clock()
                token = self._refresh()
                margin = min(60, token.expires_in / 10)
                self._expires_at = started + token.expires_in - margin
                self._token = token
            return self._token.access_token

    def invalidate(self) -> None:
        """Force a refresh after an authentication failure."""
        with self._lock:
            self._token = None
            self._expires_at = 0.0
