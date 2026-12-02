# SPDX-License-Identifier: MIT
"""Ensure calendar credentials cannot be sent to another origin."""

import pytest

from controllers.calendar.oauth_rest import OAuthRestClient
from controllers.calendar.oauth_tokens import OAuthToken, OAuthTokenManager


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/events",
        "https://other.example/events",
        "https://example.com@other.example/events",
        "https://example.com/events#fragment",
    ],
)
def test_reject_untrusted_url(url: str) -> None:
    def refresh() -> OAuthToken:
        raise AssertionError("Token requested for untrusted URL")

    client = OAuthRestClient("https://example.com", OAuthTokenManager(refresh))
    with pytest.raises(ValueError, match="origin mismatch"):
        client.get(url)
