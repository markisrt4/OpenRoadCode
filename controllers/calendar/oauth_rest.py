# SPDX-License-Identifier: MIT
"""Authenticated JSON requests for calendar APIs."""

from __future__ import annotations

import json
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from .ics_source import _NoRedirect
from .oauth_tokens import OAuthTokenManager

_MAX_BYTES = 16 * 1024 * 1024


class OAuthRestClient:
    """Read JSON from a single trusted HTTPS API origin."""

    def __init__(self, origin: str, tokens: OAuthTokenManager) -> None:
        parsed = urlsplit(origin)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Expected HTTPS API origin")
        self._origin = parsed.netloc
        self._tokens = tokens

    def get(self, url: str) -> dict[str, object]:
        """Retrieve a JSON object, retrying authentication once."""
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != self._origin or parsed.fragment:
            raise ValueError("Calendar API origin mismatch")
        for attempt in range(2):
            request = Request(
                url,
                headers={
                    "Authorization": f"Bearer {self._tokens.access_token()}",
                    "Accept": "application/json",
                },
            )
            try:
                with build_opener(_NoRedirect()).open(request, timeout=30) as response:
                    raw = response.read(_MAX_BYTES + 1)
                if len(raw) > _MAX_BYTES:
                    raise ValueError("Oversized calendar response")
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError("Expected calendar JSON object")
                return dict(data)
            except HTTPError as error:
                status = error.code
                error.close()
                if status == 401 and attempt == 0:
                    self._tokens.invalidate()
                    continue
                raise RuntimeError(f"Calendar API HTTP {status}") from None
            except (OSError, ValueError):
                raise RuntimeError("Calendar API request failed") from None
        raise RuntimeError("Calendar API authentication failed")
