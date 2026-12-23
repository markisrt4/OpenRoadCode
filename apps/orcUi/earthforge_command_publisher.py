# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief In-process map command ingress; native calls remain on the surface owner."""

from __future__ import annotations

import logging
import time
from collections import deque
from collections.abc import Mapping
from threading import Lock, get_ident
from typing import Any, Protocol

from messaging.publisher_if import PublisherIf
from protocols.map_renderer.map_renderer_protocol import (
    MAP_RENDERER_COMMAND_TOPIC,
    MapRendererCommand,
)

LOGGER = logging.getLogger(__name__)
Command = MapRendererCommand


class CameraSurface(Protocol):
    """! @brief Subset of the existing native surface used by camera commands."""

    def view(self) -> tuple[float, float, float, float, float]:
        """! @brief Return longitude, latitude, zoom, bearing and pitch in native units.
        @param self Instance owning this operation.
        @return Native camera tuple.
        """
        ...

    def set_camera(
        self,
        longitude: float,
        latitude: float,
        zoom: float,
        bearing: float,
        pitch: float,
        follow: bool,
    ) -> None:
        """! @brief Apply the complete native camera and follow state.
        @param self Instance owning this operation.
        @param longitude Longitude in degrees.
        @param latitude Latitude in degrees.
        @param zoom Camera zoom level.
        @param bearing Camera bearing in degrees.
        @param pitch Camera pitch in degrees.
        @param follow Whether to follow vehicle position.
        """
        ...

    def set_follow(self, enabled: bool) -> None:
        """! @brief Enable or disable vehicle following.
        @param self Instance owning this operation.
        @param enabled Requested follow state.
        """
        ...

    def pan(self, right: float, up: float) -> bool:
        """! @brief Pan by screen offsets and report success.
        @param self Instance owning this operation.
        @param right Horizontal screen offset in pixels.
        @param up Vertical screen offset in pixels.
        @return Whether panning succeeded.
        """
        ...

    def zoom(self, delta: float) -> bool:
        """! @brief Apply relative zoom and report success.
        @param self Instance owning this operation.
        @param delta Relative zoom change.
        @return Whether zooming succeeded.
        """
        ...

    def set_position(
        self,
        longitude: float,
        latitude: float,
        heading: float | None,
        course: float | None,
        speed: float | None,
        smooth: bool,
        now: float,
    ) -> None:
        """! @brief Update vehicle position and motion at the supplied monotonic time.
        @param self Instance owning this operation.
        @param longitude Longitude in degrees.
        @param latitude Latitude in degrees.
        @param heading Optional vehicle heading in degrees.
        @param course Optional course in degrees.
        @param speed Optional vehicle speed in meters per second.
        @param smooth Whether to interpolate position updates.
        @param now Monotonic timestamp in seconds.
        """
        ...


class EarthForgeCommandPublisher(PublisherIf):
    """! @brief Queue commands for bounded owner-thread servicing, without IPC.

    Attach/detach delimit drawable generations. Commands received while detached
    are discarded; the existing controller must replay state after attachment.
    Only adjacent position updates are coalesced, preserving camera barriers.
    """

    SUPPORTED = frozenset(
        {
            Command.SET_CAMERA,
            Command.SET_CENTER,
            Command.SET_FOLLOW,
            Command.SET_ZOOM,
            Command.SET_BEARING,
            Command.SET_PITCH,
            Command.PAN_SCREEN,
            Command.SET_POSITION,
        }
    )

    def __init__(self, capacity: int = 1024) -> None:
        """! @brief Initialize the bounded queue on its owner thread.
        @param self Instance owning this operation.
        @param capacity Maximum number of queued commands.
        """
        if capacity < 1:
            raise ValueError("capacity must be positive")
        self._owner = get_ident()
        self._lock = Lock()
        self._capacity = capacity
        self._pending: deque[tuple[Command, dict[str, Any]]] = deque()
        self._surface: CameraSurface | None = None
        self._closed = False
        self._follow = False
        self._reported: set[Command] = set()

    def _check_owner(self) -> None:
        if get_ident() != self._owner:
            raise RuntimeError("EarthForge command servicing requires the owner thread")

    def attach(self, surface: CameraSurface) -> None:
        """! @brief Attach a new surface generation on the owner thread.
        @param self Instance owning this operation.
        @param surface Native camera surface for the new generation.
        """
        self._check_owner()
        with self._lock:
            if self._closed or self._surface is not None:
                raise RuntimeError("EarthForge command publisher cannot attach")
            self._pending.clear()
            self._follow = False
            self._surface = surface

    @property
    def follow_enabled(self) -> bool:
        """! @brief Return the owner-thread follow state.
        @param self Instance owning this operation.
        @return Whether following is enabled.
        """
        self._check_owner()
        return self._follow

    def restore_camera(self, view: tuple[float, float, float, float, float], follow: bool) -> None:
        """! @brief Restore retained camera and follow state on the attached surface.
        @param self Instance owning this operation.
        @param view Retained longitude, latitude, zoom, bearing and pitch.
        @param follow Whether to follow vehicle position.
        """
        self._check_owner()
        if self._surface is None:
            raise RuntimeError("No attached EarthForge surface")
        self._surface.set_camera(*view, follow)
        self._follow = follow

    def detach(self) -> None:
        """! @brief Discard pending commands and detach the surface.
        @param self Instance owning this operation.
        """
        self._check_owner()
        with self._lock:
            self._surface = None
            self._pending.clear()

    def close(self) -> None:
        """! @brief Permanently close command ingress and discard pending work.
        @param self Instance owning this operation.
        """
        self._check_owner()
        with self._lock:
            self._closed = True
            self._surface = None
            self._pending.clear()

    def publish(self, topic: str, payload: Mapping[str, Any]) -> None:
        """! @brief Queue a supported command from any thread, coalescing adjacent positions.
        @param self Instance owning this operation.
        @param topic Map renderer command topic.
        @param payload Command fields.
        """
        if topic != MAP_RENDERER_COMMAND_TOPIC:
            raise ValueError("unexpected EarthForge command topic")
        command = Command(payload["command"])
        with self._lock:
            if self._closed:
                raise RuntimeError("EarthForge command publisher is closed")
            if command not in self.SUPPORTED:
                if command not in self._reported:
                    self._reported.add(command)
                    LOGGER.debug("EarthForge command not supported: %s", command)
                return
            if self._surface is None:
                return
            entry = (command, dict(payload))
            if (
                command == Command.SET_POSITION
                and self._pending
                and self._pending[-1][0] == command
            ):
                self._pending[-1] = entry
            elif len(self._pending) >= self._capacity:
                raise ValueError("EarthForge command queue is full")
            else:
                self._pending.append(entry)

    def drain(self, limit: int = 64) -> int:
        """! @brief Apply up to the requested number of commands on the owner thread.
        @param self Instance owning this operation.
        @param limit Maximum commands to service.
        @return Number of commands applied.
        """
        self._check_owner()
        if limit < 1:
            raise ValueError("limit must be positive")
        count = 0
        while count < limit:
            with self._lock:
                surface = self._surface
                if surface is None or not self._pending:
                    break
                command, payload = self._pending.popleft()
            self._apply(surface, command, payload)
            count += 1
        return count

    def _apply(
        self,
        surface: CameraSurface,
        command: Command,
        data: dict[str, Any],
    ) -> None:
        if command == Command.SET_CAMERA:
            self._follow = bool(data.get("follow_position", False))
            surface.set_camera(
                data["longitude"],
                data["latitude"],
                data["zoom"],
                data["bearing"],
                data["pitch"],
                self._follow,
            )
        elif command == Command.SET_FOLLOW:
            self._follow = bool(data["enabled"])
            surface.set_follow(self._follow)
        elif command == Command.PAN_SCREEN:
            self._follow = False
            surface.pan(data["right_px"], data["up_px"])
        elif command == Command.SET_POSITION:
            surface.set_position(
                data["longitude"],
                data["latitude"],
                data.get("heading"),
                data.get("course"),
                data.get("speed_m_s", data.get("speed")),
                data.get("smooth", False),
                time.monotonic(),
            )
        else:
            longitude, latitude, zoom, bearing, pitch = surface.view()
            if command == Command.SET_ZOOM:
                surface.zoom(data["zoom"] - zoom)
                self._follow = False
                return
            if command == Command.SET_CENTER:
                longitude, latitude = data["longitude"], data["latitude"]
            elif command == Command.SET_BEARING:
                bearing = data["bearing"]
            elif command == Command.SET_PITCH:
                pitch = data["pitch"]
            surface.set_camera(longitude, latitude, zoom, bearing, pitch, self._follow)
