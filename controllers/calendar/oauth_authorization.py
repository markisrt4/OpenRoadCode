# SPDX-License-Identifier: MIT
"""OAuth authorization request construction and callback validation."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlencode, urlsplit

from .oauth_exchange import create_pkce, exchange_token
from .oauth_tokens import OAuthToken


@dataclass(frozen=True)
class AuthorizationRequest:
    """One authorization transaction with state and PKCE binding."""

    url: str
    redirect_uri: str
    client_id: str
    state: str = field(repr=False)
    verifier: str = field(repr=False)

    def exchange(
        self, callback: str, token_endpoint: str, client_secret: str | None = None
    ) -> OAuthToken:
        """Validate the callback before exchanging its authorization code."""
        actual = urlsplit(callback)
        expected = urlsplit(self.redirect_uri)
        if (actual.scheme, actual.netloc, actual.path) != (
            expected.scheme,
            expected.netloc,
            expected.path,
        ) or actual.fragment:
            raise ValueError("OAuth callback mismatch")
        values = parse_qs(actual.query)
        states = values.get("state", [])
        codes = values.get("code", [])
        if (
            "error" in values
            or len(states) != 1
            or not secrets.compare_digest(states[0], self.state)
            or len(codes) != 1
        ):
            raise ValueError("OAuth authorization failed")
        fields = {
            "grant_type": "authorization_code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "code": codes[0],
            "code_verifier": self.verifier,
        }
        if client_secret:
            fields["client_secret"] = client_secret
        return exchange_token(token_endpoint, fields)


def begin_authorization(
    endpoint: str,
    client_id: str,
    redirect_uri: str,
    scope: str,
    *,
    extra: dict[str, str] | None = None,
) -> AuthorizationRequest:
    """Build an authorization URL with random state and S256 PKCE."""
    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname or parsed.query or parsed.fragment:
        raise ValueError("Invalid OAuth authorization endpoint")
    redirect = urlsplit(redirect_uri)
    if (
        redirect.scheme != "http"
        or redirect.hostname not in {"127.0.0.1", "localhost", "::1"}
        or redirect.username is not None
        or redirect.password is not None
        or redirect.query
        or redirect.fragment
    ):
        raise ValueError("Expected loopback OAuth callback")
    verifier, challenge = create_pkce()
    state = secrets.token_urlsafe(32)
    fields = {
        **(extra or {}),
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": scope,
        "response_type": "code",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return AuthorizationRequest(
        f"{endpoint}?{urlencode(fields)}", redirect_uri, client_id, state, verifier
    )
