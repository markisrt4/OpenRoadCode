# SPDX-License-Identifier: MIT
"""Tracked-camera lifecycle within the existing native/Cesium map runtime."""

import time
from _thread import RLock
from collections import deque
from typing import Protocol

from controllers.map_renderer.map_camera_runtime import MapCameraRuntime
from controllers.navigation.virtual_flight_controller import VirtualFlightController
from ui.navigation.aircraft_camera_if import AircraftCameraFrame, AircraftCameraMode
from ui.navigation.map_platform_if import MapPlatform, MapPlatformState
from ui.navigation.map_runtime_if import MapRuntimeIf, MapRuntimeState

_BROWSER_CAMERAS = (
    AircraftCameraMode.CHASE,
    AircraftCameraMode.COCKPIT,
    AircraftCameraMode.FREE_LOOK,
)


class _AircraftViewer(Protocol):
    def update_aircraft_camera(self, frame: AircraftCameraFrame | None) -> None: ...


class TrackedCameraRuntimeMixin:
    """Provide aircraft camera operations using the mounted navigation renderers."""

    _lock: RLock
    _closed: bool
    _host: int | None
    _flight: VirtualFlightController
    _platforms: tuple[MapPlatform, ...]
    _state: MapPlatformState
    _viewer: _AircraftViewer
    _native: MapRuntimeIf

    def _request_platform(self, platform: MapPlatform) -> None:
        raise NotImplementedError

    def _current(self, generation: int) -> bool:
        raise NotImplementedError

    def _init_aircraft_camera(
        self,
        aircraft_camera: MapCameraRuntime | None,
        terrain_requirement: str,
    ) -> None:
        self._terrain_requirement = terrain_requirement
        self._aircraft_selections: deque[str] = deque(maxlen=16)
        self._aircraft_camera = aircraft_camera
        self._aircraft_mode: AircraftCameraMode | None = None
        self._aircraft_platform: MapPlatform | None = None
        self._aircraft_frame: AircraftCameraFrame | None = None
        self._sent_aircraft_frame: AircraftCameraFrame | None = None
        self._previous_aircraft_platform: MapPlatform | None = None
        self._aircraft_requested_at = 0.0

    def poll_selected_aircraft(self) -> str | None:
        with self._lock:
            return self._aircraft_selections.popleft() if self._aircraft_selections else None

    def _camera_platform(self, mode: AircraftCameraMode) -> MapPlatform:
        if mode in _BROWSER_CAMERAS:
            return MapPlatform.CESIUM
        camera = self._aircraft_camera
        if mode is AircraftCameraMode.ORBIT and camera is not None:
            if camera.supports_aircraft_altitude or (
                self._state.active is MapPlatform.CESIUM
                and camera.previously_reported_aircraft_altitude
            ):
                return MapPlatform.MAPLIBRE
            return MapPlatform.CESIUM
        return MapPlatform.MAPLIBRE

    def aircraft_camera_limit(self, mode: AircraftCameraMode) -> str:
        """Expose mode availability from the mounted map and renderer handshake."""
        with self._lock:
            if self._closed or self._host is None or self._aircraft_camera is None:
                return "Open Navigation to use aircraft cameras"
            if self._flight.frame is not None:
                return "Stop virtual flight before using an aircraft camera"
            platform = self._camera_platform(mode)
            if platform not in self._platforms:
                return "This view requires the 3D map"
            return self._terrain_requirement if platform is MapPlatform.CESIUM else ""

    def begin_aircraft_camera(self, mode: AircraftCameraMode) -> None:
        with self._lock:
            if self._previous_aircraft_platform is None and self._aircraft_camera is not None:
                self._previous_aircraft_platform = self._state.requested
                self._aircraft_camera.borrow_aircraft_camera()
            self._aircraft_mode = mode
            self._aircraft_requested_at = time.monotonic()
            self._aircraft_frame = None
            platform = self._camera_platform(mode)
            self._aircraft_platform = platform
            if platform is not self._state.requested:
                if self._aircraft_camera is not None and platform is MapPlatform.MAPLIBRE:
                    self._aircraft_camera.invalidate_aircraft_renderer()
                self._request_platform(platform)

    def update_aircraft_camera(self, frame: AircraftCameraFrame) -> str:
        with self._lock:
            camera = self._aircraft_camera
            if camera is None or frame.mode is not self._aircraft_mode:
                return "Aircraft camera was closed"
            expected = self._aircraft_platform
            if self._state.requested is not expected or self._state.error:
                return self._state.error or self._state.status
            if expected is MapPlatform.CESIUM:
                self._aircraft_frame = frame
            if self._state.busy:
                if time.monotonic() - self._aircraft_requested_at > 30:
                    return "Aircraft camera renderer did not open"
                return ""
            if self._state.active is MapPlatform.MAPLIBRE:
                health = self._native.state
                if isinstance(health, MapRuntimeState) and not health.running:
                    if health.error:
                        return health.error
                    if time.monotonic() - self._aircraft_requested_at > 30:
                        return "Native renderer did not open"
                    return ""
                if (
                    frame.position.altitude_m is not None
                    and not camera.supports_aircraft_altitude
                    and time.monotonic() - self._aircraft_requested_at < 3
                ):
                    return ""
                return camera.render_aircraft_camera(frame)
            return ""

    def end_aircraft_camera(self) -> None:
        with self._lock:
            self._end_aircraft_camera(restore_platform=True)

    def _end_aircraft_camera(self, *, restore_platform: bool) -> None:
        previous = self._previous_aircraft_platform
        if previous is None:
            return
        self._previous_aircraft_platform = None
        self._aircraft_mode = self._aircraft_frame = None
        self._aircraft_platform = None
        if self._aircraft_camera is not None:
            self._aircraft_camera.restore_aircraft_camera()
        if restore_platform and previous is not self._state.requested:
            self._request_platform(previous)

    def _deliver_aircraft_camera(self, generation: int) -> bool:
        with self._lock:
            if not self._current(generation):
                return False
            mode, frame = self._aircraft_mode, self._aircraft_frame
        if frame != self._sent_aircraft_frame:
            self._viewer.update_aircraft_camera(frame)
            self._sent_aircraft_frame = frame
            self._sent_position = None
        return mode is not None
