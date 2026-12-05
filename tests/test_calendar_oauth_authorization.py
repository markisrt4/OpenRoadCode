# SPDX-License-Identifier: MIT
"""Test authorization callback validation without network access."""

from urllib.parse import parse_qs, urlsplit

import pytest

from controllers.calendar.oauth_authorization import begin_authorization


def test_authorization_uses_pkce() -> None:
    request = begin_authorization(
        "https://example.com/authorize", "client", "http://127.0.0.1:8768/callback", "read"
    )
    fields = parse_qs(urlsplit(request.url).query)
    assert fields["code_challenge_method"] == ["S256"]
    assert fields["state"] == [request.state]
    assert request.verifier not in request.url
    with pytest.raises(ValueError, match="authorization failed"):
        request.exchange(
            "http://127.0.0.1:8768/callback?state=wrong&code=example",
            "https://example.com/token",
        )


def test_callback_origin_mismatch() -> None:
    request = begin_authorization(
        "https://example.com/authorize", "client", "http://127.0.0.1:8768/callback", "read"
    )
    with pytest.raises(ValueError, match="callback mismatch"):
        request.exchange("http://localhost:8768/callback", "https://example.com/token")
