# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Client for publishing native map-renderer commands on the ORC message bus."""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from threading import Lock
from typing import Any

from common.logging.structured import current_operation, event
from messaging.publisher_if import PublisherIf
from messaging.zeromq.publisher import ZeroMqPublisher
from ui.navigation.aircraft_camera_if import AircraftCameraFrame

from .map_renderer_protocol import MAP_RENDERER_COMMAND_TOPIC, MapRendererCommand

LOGGER = logging.getLogger("map_renderer.client")


class MapRendererUnavailableError(RuntimeError):
    """Raised when a map-renderer command cannot be published."""


class MapRendererCommandError(RuntimeError):
    """Retained for compatibility with callers of the former request/reply client."""


class MapRendererClient:
    """Publish asynchronous map-renderer commands through the ORC broker.

    The publisher is created eagerly and used directly by the UI thread. ZeroMQ
    PUB sends are non-blocking for this local in-process command path, so an
    extra Python queue/sender thread only adds scheduling latency to interactive
    camera controls and can accumulate stale camera commands.
    """

    def __init__(
        self,
        publisher: PublisherIf | None = None,
        *,
        endpoint: str | None = None,
        timeout_ms: int | None = None,
    ) -> None:
        del timeout_ms
        self._publisher = publisher or (
            ZeroMqPublisher(endpoint) if endpoint else ZeroMqPublisher()
        )
        self._owns_publisher = publisher is None
        self._publisher_lock = Lock()
        self._closed = False
        self._send_error: Exception | None = None

    def close(self) -> None:
        with self._publisher_lock:
            if self._closed:
                return
            self._closed = True
            if self._owns_publisher:
                self._publisher.close()

    def set_camera(
        self,
        latitude: float,
        longitude: float,
        zoom: float,
        bearing: float = 0.0,
        pitch: float = 0.0,
        *,
        follow_position: bool = False,
    ) -> None:
        command = {
            "command": MapRendererCommand.SET_CAMERA,
            "latitude": latitude,
            "longitude": longitude,
            "zoom": zoom,
            "bearing": bearing,
            "pitch": pitch,
        }
        if follow_position:
            command["follow_position"] = True
        self._send_command(command)

    def set_aircraft_camera(self, frame: AircraftCameraFrame, sequence: int, zoom: float) -> None:
        """Send a camera-only command; the altitude is metres and wire angles are degrees."""
        self._send_command(
            {
                "command": MapRendererCommand.SET_AIRCRAFT_CAMERA,
                "sequence": sequence,
                "latitude": math.degrees(frame.position.latitude_rad),
                "longitude": math.degrees(frame.position.longitude_rad),
                "altitude_m": frame.position.altitude_m,
                "bearing": math.degrees(frame.heading_rad) % 360,
                "pitch": 90 + math.degrees(frame.pitch_rad)
                if frame.position.altitude_m is not None
                else 0,
                "zoom": zoom,
            }
        )

    def set_zoom(self, zoom: float) -> None:
        self._send_command({"command": MapRendererCommand.SET_ZOOM, "zoom": zoom})

    def set_follow(self, enabled: bool) -> None:
        """Suspend/resume frame-driven follow without moving a manual camera."""
        self._send_command({"command": MapRendererCommand.SET_FOLLOW, "enabled": enabled})

    def set_bearing(self, bearing: float) -> None:
        self._send_command({"command": MapRendererCommand.SET_BEARING, "bearing": bearing})

    def set_pitch(self, pitch: float) -> None:
        self._send_command({"command": MapRendererCommand.SET_PITCH, "pitch": pitch})

    def pan_screen(self, right_px: float, up_px: float) -> None:
        self._send_command(
            {
                "command": MapRendererCommand.PAN_SCREEN,
                "right_px": right_px,
                "up_px": up_px,
            }
        )

    def set_route(self, geojson: dict[str, object]) -> None:
        self._send_command({"command": MapRendererCommand.SET_ROUTE, "geojson": geojson})

    def set_aircraft(self, geojson: dict[str, object]) -> None:
        """Replace the independent aircraft overlay snapshot."""
        self._send_command({"command": MapRendererCommand.SET_AIRCRAFT, "geojson": geojson})

    def set_route_weather(self, geojson: dict[str, object]) -> None:
        """Update independent forecast markers without changing the route or camera."""
        self._send_command({"command": MapRendererCommand.SET_ROUTE_WEATHER, "geojson": geojson})

    def set_city_weather(self, geojson: dict[str, object]) -> None:
        """Update city weather labels independently of radar, POIs and route markers."""
        self._send_command({"command": MapRendererCommand.SET_CITY_WEATHER, "geojson": geojson})

    def search_weather_cities(self, request_id: int) -> None:
        """Ask the native map for a spaced selection of cities in its current viewport."""
        self._send_command(
            {"command": MapRendererCommand.SEARCH_WEATHER_CITIES, "request_id": request_id}
        )

    def set_center(self, latitude: float, longitude: float) -> None:
        self._send_command(
            {"command": MapRendererCommand.SET_CENTER, "latitude": latitude, "longitude": longitude}
        )

    def set_position(
        self,
        latitude: float,
        longitude: float,
        *,
        heading_deg: float | None = None,
        course_deg: float | None = None,
        speed_m_s: float | None = None,
        smooth: bool = False,
    ) -> None:
        """Set a fix with optional true-north direction and bounded visual prediction."""
        for value in (heading_deg, course_deg, speed_m_s):
            if value is not None and not math.isfinite(value):
                raise ValueError("vehicle motion must be finite")
        if speed_m_s is not None and speed_m_s < 0.0:
            raise ValueError("vehicle speed must not be negative")
        command = {
            "command": MapRendererCommand.SET_POSITION,
            "latitude": latitude,
            "longitude": longitude,
        }
        if smooth or any(value is not None for value in (heading_deg, course_deg, speed_m_s)):
            command.update(
                heading=heading_deg, course=course_deg, speed_m_s=speed_m_s, smooth=smooth
            )
        self._send_command(command)

    def set_poi_focus(self, category: str | None, enabled: bool = True) -> None:
        self._send_command(
            {
                "command": MapRendererCommand.SET_POI_FOCUS,
                "category": category or "",
                "enabled": enabled if category else False,
            }
        )

    def set_weather_radar(
        self,
        tile_url: str | None,
        *,
        enabled: bool = True,
        frame_time: int | None = None,
        opacity: float = 0.65,
        max_zoom: int = 22,
    ) -> None:
        """Show, update, or hide the weather-radar raster overlay."""
        if not 0.0 <= opacity <= 1.0:
            raise ValueError("weather radar opacity must be between 0.0 and 1.0")
        if not 0 <= max_zoom <= 22:
            raise ValueError("weather radar max zoom must be between 0 and 22")
        self._send_command(
            {
                "command": MapRendererCommand.SET_WEATHER_RADAR,
                "tile_url": tile_url or "",
                "enabled": enabled,
                "frame_time": frame_time,
                "opacity": opacity,
                "max_zoom": max_zoom,
            }
        )

    def set_weather_field(
        self,
        tile_url: str | None,
        *,
        enabled: bool = True,
        frame_time: int | None = None,
        opacity: float = 0.45,
        max_zoom: int = 22,
    ) -> None:
        """Show, update, or hide the temperature/wind raster overlay."""
        if not 0.0 <= opacity <= 1.0:
            raise ValueError("weather field opacity must be between 0.0 and 1.0")
        if not 0 <= max_zoom <= 22:
            raise ValueError("weather field max zoom must be between 0 and 22")
        self._send_command(
            {
                "command": MapRendererCommand.SET_WEATHER_FIELD,
                "tile_url": tile_url or "",
                "enabled": enabled,
                "frame_time": frame_time,
                "opacity": opacity,
                "max_zoom": max_zoom,
            }
        )

    def set_poi_results(self, geojson: dict[str, object]) -> None:
        self._send_command({"command": MapRendererCommand.SET_POI_RESULTS, "geojson": geojson})

    def fit_bounds(
        self, south: float, west: float, north: float, east: float, padding: float = 40.0
    ) -> None:
        self._send_command(
            {
                "command": MapRendererCommand.FIT_BOUNDS,
                "south": south,
                "west": west,
                "north": north,
                "east": east,
                "padding": padding,
            }
        )

    def fit_dataset(self, padding: float = 24.0) -> None:
        """Frame the installed offline map dataset."""
        self._send_command({"command": MapRendererCommand.FIT_DATASET, "padding": padding})

    def _send_command(self, command: Mapping[str, Any]) -> None:
        with self._publisher_lock:
            if self._closed:
                raise MapRendererUnavailableError("map renderer client is closed")
            if self._send_error is not None:
                raise MapRendererUnavailableError(
                    "unable to publish map renderer command"
                ) from self._send_error
            command = dict(command)
            if current_operation():
                command["operation_id"] = current_operation()
            try:
                self._publisher.publish(MAP_RENDERER_COMMAND_TOPIC, command)
                event(
                    LOGGER,
                    logging.INFO
                    if command["command"] == MapRendererCommand.SET_ROUTE
                    else logging.DEBUG,
                    "command.published",
                    "Map command published",
                    command=str(command["command"]),
                )
            except (RuntimeError, OSError) as exc:
                event(
                    LOGGER,
                    logging.ERROR,
                    "command.publish_failed",
                    "Map command publication failed",
                    command=str(command["command"]),
                    exception_type=type(exc).__name__,
                )
                self._send_error = exc
                raise MapRendererUnavailableError("unable to publish map renderer command") from exc
