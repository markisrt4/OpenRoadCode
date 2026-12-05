# SPDX-License-Identifier: MIT
"""Hardware-free tests for calendar OAuth token lifecycle."""

from controllers.calendar.oauth_tokens import OAuthToken, OAuthTokenManager


def test_token_lifecycle() -> None:
    now = 0.0
    calls = 0

    def clock() -> float:
        return now

    def refresh() -> OAuthToken:
        nonlocal calls
        calls += 1
        return OAuthToken(str(calls), 100)

    manager = OAuthTokenManager(refresh, clock=clock)
    assert manager.access_token() == "1"
    now = 89
    assert manager.access_token() == "1"
    now = 90
    assert manager.access_token() == "2"
    manager.invalidate()
    assert manager.access_token() == "3"


def test_token_repr_excludes_credentials() -> None:
    token = OAuthToken("private-access", 100, "private-refresh")
    assert "private-access" not in repr(token)
    assert "private-refresh" not in repr(token)
