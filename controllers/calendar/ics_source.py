# SPDX-License-Identifier: MIT
"""Bounded ICS source retrieval without logging subscription URLs."""

from email.message import Message
from http.client import HTTPResponse
from pathlib import Path
from typing import cast
from urllib.request import HTTPRedirectHandler, Request, build_opener

_MAX_BYTES = 16 * 1024 * 1024


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self, req: Request, fp: HTTPResponse, code: int, msg: str, headers: Message, newurl: str
    ) -> None:
        return None


def read_ics_source(source: str, timeout_seconds: float = 30) -> str:
    """Read a local file or HTTPS subscription with a bounded payload."""
    if source.startswith("https://"):
        opener = build_opener(_NoRedirect())
        request = Request(source, headers={"Accept": "text/calendar"})
        with opener.open(request, timeout=timeout_seconds) as response:
            data = cast(bytes, response.read(_MAX_BYTES + 1))
    elif Path(source).is_absolute():
        with Path(source).open("rb") as stream:
            data = stream.read(_MAX_BYTES + 1)
    else:
        raise ValueError("Expected an absolute path or HTTPS subscription")
    if len(data) > _MAX_BYTES:
        raise ValueError("Calendar snapshot exceeds size limit")
    return data.decode("utf-8-sig")
