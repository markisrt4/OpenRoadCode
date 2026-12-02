# SPDX-License-Identifier: MIT
"""OAuth token exchanges with bounded HTTPS transport and PKCE."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
from collections.abc import Callable, Mapping
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from .ics_source import _NoRedirect
from .oauth_tokens import OAuthToken
from urllib.request import build_opener


def create_pkce() -> tuple[str, str]:
    """Return a random verifier and its S256 challenge."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def exchange_token(endpoint: str, fields: Mapping[str, str]) -> OAuthToken:
    """Exchange credentials without exposing endpoint response details."""
    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("OAuth token endpoint must use HTTPS")
    request = Request(
        endpoint,
        data=urlencode(fields).encode("ascii"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with build_opener(_NoRedirect()).open(request, timeout=30) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError("Oversized token response")
        data = json.loads(raw)
        access = data["access_token"]
        lifetime = data["expires_in"]
        refresh = data.get("refresh_token")
        if not isinstance(access, str) or type(lifetime) is not int:
            raise ValueError("Invalid token response")
        if refresh is not None and not isinstance(refresh, str):
            raise ValueError("Invalid refresh token")
        return OAuthToken(access, lifetime, refresh)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise RuntimeError("OAuth token exchange failed") from None


def refresh_access_token(
    endpoint: str,
    client_id: str,
    load_refresh_token: Callable[[], str],
    save_refresh_token: Callable[[str], None],
    *,
    client_secret: str | None = None,
    exchange: Callable[[str, Mapping[str, str]], OAuthToken] = exchange_token,
) -> OAuthToken:
    """Refresh access and persist a rotated refresh credential."""
    previous = load_refresh_token()
    fields = {
        "grant_type": "refresh_token",
        "client_id": client_id,
        "refresh_token": previous,
    }
    if client_secret is not None:
        fields["client_secret"] = client_secret
    token = exchange(endpoint, fields)
    if token.refresh_token and token.refresh_token != previous:
        save_refresh_token(token.refresh_token)
    return token
