# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Spotify application controller backed by the Spotify Web API."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote, urlencode

from common.logging.structured import event
from controllers.spotify.spotify_controller_if import SpotifyControllerIf
from controllers.spotify.spotify_state import SpotifyState
from protocols.spotify import SpotifyWebApiClient
from protocols.spotify.spotify_web_api_client import SpotifyWebApiError
from ui.media.spotify_library import SpotifyLibraryTrack, SpotifyPlaylist

LOGGER = logging.getLogger("media.spotify.api")


class SpotifyWebApiController(SpotifyControllerIf):
    """Control Spotify playback and read user media through the Web API."""

    def __init__(self, client: SpotifyWebApiClient) -> None:
        self._client = client
        self._last_state = SpotifyState(is_available=False, status_message="Spotify not loaded")
        self._state_failed = False

    def current_state(self) -> SpotifyState:
        try:
            response = self._client.request_json("GET", "/me/player")
            if response is None:
                self._last_state = SpotifyState(
                    is_available=False, status_message="No active Spotify playback"
                )
            else:
                self._last_state = self._create_state(response)
            if self._state_failed:
                event(LOGGER, logging.INFO, "api.state_recovered", "Spotify state API recovered")
            self._state_failed = False
            return self._last_state
        except Exception as exc:
            if not self._state_failed:
                event(
                    LOGGER,
                    logging.WARNING,
                    "api.state_failed",
                    "Spotify state API unavailable",
                    exception_type=type(exc).__name__,
                    http_status=exc.status_code if isinstance(exc, SpotifyWebApiError) else None,
                )
            self._state_failed = True
            self._last_state = SpotifyState(
                is_available=False, status_message=f"Spotify error: {exc}"
            )
            return self._last_state

    def search_track(self, artist: str, title: str) -> str | None:
        """Resolve a MusicForge track, tolerating Spotify edition suffixes."""
        import re
        import unicodedata

        def normalize(value: str) -> str:
            value = unicodedata.normalize("NFKD", str(value)).casefold()
            value = "".join(char for char in value if not unicodedata.combining(char))
            return " ".join(re.findall(r"[a-z0-9]+", value))

        def base_title(value: str) -> str:
            # Ignore edition annotations, not meaningful words in the song title.
            value = re.sub(
                r"\s*[-–—]\s*(?:\d{4}\s*)?(?:remaster(?:ed)?|"
                r"radio edit|mono|stereo|live|version)\b.*$",
                "",
                value,
                flags=re.IGNORECASE,
            )
            value = re.sub(
                r"\s*[([](?:\d{4}\s*)?(?:remaster(?:ed)?|"
                r"radio edit|mono|stereo|live|version)\b[^)\]]*[)\]]",
                "",
                value,
                flags=re.IGNORECASE,
            )
            return normalize(value)

        primary_artist = re.split(r"\s+(?:feat\.?|ft\.?)\s+", artist, maxsplit=1, flags=re.I)[
            0
        ].strip()
        query = urlencode(
            {"q": f"track:{title} artist:{primary_artist}", "type": "track", "limit": 10}
        )
        response = self._client.request_json("GET", f"/search?{query}") or {}
        items = (response.get("tracks") or {}).get("items") or []
        target_artist, target_title = normalize(primary_artist), base_title(title)
        LOGGER.info(
            "Spotify search artist=%r title=%r candidates=%r",
            artist,
            title,
            [
                (
                    item.get("name"),
                    [
                        entry.get("name")
                        for entry in item.get("artists") or []
                        if isinstance(entry, dict)
                    ],
                )
                for item in items
                if isinstance(item, dict)
            ],
        )
        for item in items:
            if not isinstance(item, dict):
                continue
            names = [
                normalize(entry.get("name", ""))
                for entry in item.get("artists") or []
                if isinstance(entry, dict)
            ]
            if target_artist in names and base_title(item.get("name", "")) == target_title:
                uri = item.get("uri")
                if isinstance(uri, str) and uri.startswith("spotify:track:"):
                    return uri
        return None

    def play(self) -> None:
        self._client.request("PUT", "/me/player/play")

    def pause(self) -> None:
        self._client.request("PUT", "/me/player/pause")

    def play_pause(self) -> None:
        self.pause() if self.current_state().is_playing else self.play()

    def next_track(self) -> None:
        self._client.request("POST", "/me/player/next")

    def previous_track(self) -> None:
        self._client.request("POST", "/me/player/previous")

    def set_volume_percent(self, volume_percent: int) -> None:
        self._client.request(
            "PUT", f"/me/player/volume?volume_percent={max(0, min(100, volume_percent))}"
        )

    def seek_to_position_ms(self, position_ms: int) -> None:
        self._client.request("PUT", f"/me/player/seek?position_ms={max(0, position_ms)}")

    def transfer_playback(self, device_id: str, *, play: bool = True) -> None:
        device_id = device_id.strip()
        if not device_id:
            raise ValueError("device_id cannot be empty")
        self._client.request("PUT", "/me/player", body={"device_ids": [device_id], "play": play})

    def saved_tracks(self, *, limit: int = 20) -> tuple[SpotifyLibraryTrack, ...]:
        response = (
            self._client.request_json(
                "GET", f"/me/tracks?{urlencode({'limit': self._limit(limit)})}"
            )
            or {}
        )
        return tuple(
            track
            for item in response.get("items") or []
            if isinstance(item, dict)
            for track in [self._library_track(item.get("track"))]
            if track is not None
        )

    def recently_played(self, *, limit: int = 20) -> tuple[SpotifyLibraryTrack, ...]:
        response = (
            self._client.request_json(
                "GET", f"/me/player/recently-played?{urlencode({'limit': self._limit(limit)})}"
            )
            or {}
        )
        tracks = []
        for item in response.get("items") or []:
            if isinstance(item, dict):
                track = self._library_track(item.get("track"), played_at=item.get("played_at"))
                if track is not None:
                    tracks.append(track)
        return tuple(tracks)

    def playlists(self, *, limit: int = 20) -> tuple[SpotifyPlaylist, ...]:
        """Return playlist summaries owned or followed by the current user."""
        response = (
            self._client.request_json(
                "GET", f"/me/playlists?{urlencode({'limit': self._limit(limit)})}"
            )
            or {}
        )
        playlists = []
        for item in response.get("items") or []:
            if not isinstance(item, dict):
                continue
            playlist_id = item.get("id")
            name = item.get("name")
            uri = item.get("uri")
            if (
                not isinstance(playlist_id, str)
                or not playlist_id
                or not isinstance(name, str)
                or not name
                or not isinstance(uri, str)
                or not uri
            ):
                continue
            image_url = None
            images = item.get("images")
            if isinstance(images, list):
                for image in images:
                    url = image.get("url") if isinstance(image, dict) else None
                    if isinstance(url, str):
                        image_url = url
                        break
            items = item.get("items")
            if not isinstance(items, dict):
                items = item.get("tracks")
            count = items.get("total") if isinstance(items, dict) else None
            owner = item.get("owner")
            owner_name = owner.get("display_name") if isinstance(owner, dict) else None
            playlists.append(
                SpotifyPlaylist(
                    playlist_id=playlist_id,
                    name=name,
                    uri=uri,
                    image_url=image_url,
                    item_count=count if isinstance(count, int) else None,
                    owner_name=owner_name if isinstance(owner_name, str) else None,
                )
            )
        return tuple(playlists)

    def playlist_tracks(
        self, playlist_id: str, *, limit: int = 20
    ) -> tuple[SpotifyLibraryTrack, ...]:
        """Return playable tracks from a Spotify playlist."""
        playlist_id = playlist_id.strip()
        if not playlist_id:
            raise ValueError("playlist_id cannot be empty")
        response = (
            self._client.request_json(
                "GET",
                f"/playlists/{quote(playlist_id, safe='')}/items?{urlencode({'limit': self._limit(limit)})}",
            )
            or {}
        )
        tracks = []
        for item in response.get("items") or []:
            if not isinstance(item, dict):
                continue
            track = self._library_track(item.get("item") if "item" in item else item.get("track"))
            if track is not None:
                tracks.append(track)
        return tuple(tracks)

    def available_devices(self) -> tuple[dict[str, Any], ...]:
        """Return currently visible Spotify Connect devices."""
        response = self._client.request_json("GET", "/me/player/devices") or {}
        return tuple(
            d
            for d in response.get("devices", [])
            if isinstance(d, dict) and isinstance(d.get("id"), str) and d["id"]
        )

    def select_playback_device(self) -> dict[str, Any]:
        devices = self.available_devices()
        if not devices:
            raise RuntimeError(
                "No Spotify Connect devices available. Open Spotify on your phone and start a track, then retry."
            )
        active = next((d for d in devices if d.get("is_active")), None)
        if active:
            return active
        if len(devices) == 1:
            return devices[0]
        names = ", ".join(str(d.get("name", "Unnamed")) for d in devices)
        raise RuntimeError(f"No active Spotify Connect device. Available: {names}")

    def play_track(self, track_uri: str, *, device_id: str | None = None) -> None:
        track_uri = track_uri.strip()
        if not track_uri.startswith("spotify:track:"):
            raise ValueError("track_uri must be a Spotify track URI")
        path = "/me/player/play"
        if device_id:
            path += "?" + urlencode({"device_id": device_id})
        self._client.request("PUT", path, body={"uris": [track_uri]})

    def _create_state(self, response: dict[str, Any]) -> SpotifyState:
        item = response.get("item") or {}
        album = item.get("album") or {}
        artists = item.get("artists") or []
        device = response.get("device") or {}
        external_urls = item.get("external_urls") or {}
        playing = bool(response.get("is_playing"))
        supports = device.get("supports_volume")
        supports = supports if isinstance(supports, bool) else None
        return SpotifyState(
            is_available=True,
            is_playing=playing,
            track_name=item.get("name"),
            artist_name=self._extract_artist_name(artists),
            album_name=album.get("name"),
            track_uri=item.get("uri"),
            album_art_url=self._extract_album_art_url(album),
            spotify_url=external_urls.get("spotify"),
            release_date=album.get("release_date"),
            device_name=device.get("name"),
            volume_percent=device.get("volume_percent"),
            supports_volume=supports,
            progress_ms=response.get("progress_ms"),
            duration_ms=item.get("duration_ms"),
            status_message="Playing" if playing else "Paused",
        )

    @classmethod
    def _library_track(
        cls, track: object, *, played_at: object = None
    ) -> SpotifyLibraryTrack | None:
        if not isinstance(track, dict):
            return None
        name = track.get("name")
        uri = track.get("uri")
        if not isinstance(name, str) or not name or not isinstance(uri, str) or not uri:
            return None
        album = track.get("album")
        if not isinstance(album, dict):
            album = {}
        artists = track.get("artists")
        album_name = album.get("name")
        return SpotifyLibraryTrack(
            name=name,
            artist_name=cls._extract_artist_name(artists if isinstance(artists, list) else [])
            or "Unknown artist",
            album_name=album_name if isinstance(album_name, str) else None,
            uri=uri,
            album_art_url=cls._extract_album_art_url(album),
            played_at=played_at if isinstance(played_at, str) else None,
        )

    @staticmethod
    def _limit(limit: int) -> int:
        return max(1, min(50, int(limit)))

    @staticmethod
    def _extract_artist_name(artists: list[dict[str, Any]]) -> str | None:
        names = [
            str(a["name"]) for a in artists if isinstance(a, dict) and a.get("name") is not None
        ]
        return ", ".join(names) if names else None

    @staticmethod
    def _extract_album_art_url(album: dict[str, Any]) -> str | None:
        for image in album.get("images") or []:
            url = image.get("url") if isinstance(image, dict) else None
            if isinstance(url, str) and url:
                return url
        return None
