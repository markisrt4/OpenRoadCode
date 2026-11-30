# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Trace matching uses the existing configured HTTP transport and timeout."""

from unittest.mock import Mock, patch

import pytest

from protocols.valhalla.valhalla_http_client import ValhallaHttpClient


def test_trace_request_uses_configured_endpoint_and_timeout():
    request = {"shape_match": "map_snap"}
    response = Mock()
    response.json.return_value = {"edges": []}
    with patch("protocols.valhalla.valhalla_http_client.requests.post", return_value=response) as post:
        result = ValhallaHttpClient("http://127.0.0.1:8002/", timeout_seconds=2).trace_attributes(
            request
        )
    post.assert_called_once_with(
        "http://127.0.0.1:8002/trace_attributes", json=request, timeout=2
    )
    response.raise_for_status.assert_called_once()
    assert result == {"edges": []}


def test_invalid_trace_response_is_rejected():
    response = Mock()
    response.json.return_value = []
    with patch("protocols.valhalla.valhalla_http_client.requests.post", return_value=response):
        with pytest.raises(ValueError, match="not a JSON object"):
            ValhallaHttpClient().trace_attributes({})
