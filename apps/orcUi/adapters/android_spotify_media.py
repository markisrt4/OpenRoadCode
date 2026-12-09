# SPDX-License-Identifier: MIT
"""! @brief Local Android Bridge Spotify MediaSession transport (no browser or DRM)."""

from __future__ import annotations

import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class AndroidSpotifyMedia:
    """! @brief Send Spotify MediaSession requests to the local Android Bridge."""

    def __init__(self, base_url: str = "http://127.0.0.1:8772", timeout: float = 1.5):
        """! @brief Configure the bridge address and network timeout.
        @param self Instance of AndroidSpotifyMedia.
        @param base_url HTTP base URL of the Android Bridge.
        @param timeout Network timeout in seconds.
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def status(self) -> dict:
        """! @brief Fetch the bridge's current Spotify MediaSession status.
        @param self Instance of AndroidSpotifyMedia.
        @return Status object decoded from the bridge JSON response.
        @exception ValueError The bridge response does not decode to a JSON object.
        """
        with urlopen(self.base_url + "/media/spotify/status", timeout=self.timeout) as response:
            data = json.load(response)
        if not isinstance(data, dict):
            raise ValueError("Unexpected Spotify media response")
        return data

    def command(self, action: str) -> dict:
        """! @brief Post a playback command to the phone's Spotify MediaSession.
        @param self Instance of AndroidSpotifyMedia.
        @param action One of play, pause, next, or previous.
        @return Command result decoded from the bridge JSON response.
        @exception ValueError The command is unsupported or the response is not a JSON object.
        """
        if action not in {"play", "pause", "next", "previous"}:
            raise ValueError("Unsupported Spotify media command")
        request = Request(
            self.base_url + "/media/spotify/control",
            data=urlencode({"command": action}).encode("ascii"),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urlopen(request, timeout=self.timeout) as response:
            data = json.load(response)
        if not isinstance(data, dict):
            raise ValueError("Unexpected Spotify command response")
        return data
