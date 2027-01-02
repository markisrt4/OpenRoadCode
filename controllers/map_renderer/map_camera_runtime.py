# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Runtime that feeds navigation position and motion into a map camera."""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from navigationforge.geospatial import distance_m, initial_bearing_rad, wrap_angle

from common.logging.structured import event
from controllers.cache import PersistentCache
from controllers.map_renderer.map_request_handler import MapRequestHandler
from controllers.navigation.current_position import set_current_position
from controllers.navigation.position_snapshot_cache import (
    DEFAULT_POSITION_CACHE_DIRECTORY,
    PositionSnapshotCache,
)
from messaging.contracts.navigation import (
    MOTION_STATE_TOPIC,
    POSITION_STATE_TOPIC,
    MotionStateMessage,
    PositionStateMessage,
    decode_motion_state,
    decode_position_state,
)
from messaging.message_dispatcher import MessageDispatcher
from messaging.zeromq import ZeroMqSubscriber
from messaging.zeromq.endpoints import LOCAL_SUBSCRIBER_ENDPOINT
from protocols.map_renderer.aircraft_camera_protocol import (
    AIRCRAFT_CAMERA_EVENT_TOPIC,
    NativeAircraftCameraReport,
    decode_aircraft_camera_report,
)
from protocols.map_renderer.map_renderer_client import MapRendererClient
from ui.navigation import GeoPoint, MapRequestHandlerIf
from ui.navigation.aircraft_camera_if import AircraftCameraFrame
from ui.navigation.location_sharing_if import LocationSnapshot

_MIN_COURSE_UP_SPEED_M_S = 1.5
_MIN_COURSE_POSITION_DELTA_M = 4.0
_COURSE_DEADBAND_RAD = math.radians(3.0)
_COURSE_SMOOTHING_FACTOR = 0.35
_MAP_CAMERA_MANUAL_TOPIC = "map.camera.manual"
_MAX_CACHED_POSITION_AGE_SECONDS = 86400.0


class _PositionReplayOptions(TypedDict, total=False):
    heading_deg: float


class MapCameraRuntime:
    """Feed navigation position and motion into a renderer-backed map camera."""

    def __init__(
        self,
        *,
        zoom_level: float = 16.5,
        pitch_rad: float = 0.0,
        follow_enabled: bool = True,
        renderer_client: MapRendererClient | None = None,
    ) -> None:
        self._renderer_client = MapRendererClient() if renderer_client is None else renderer_client
        initial_position = self._load_cached_center(DEFAULT_POSITION_CACHE_DIRECTORY)
        self._current_position = initial_position
        self._position_observers: list[Callable[[GeoPoint | None], None]] = []
        self._manual_camera_observers: list[Callable[[], None]] = []
        self._location_observers: list[Callable[[LocationSnapshot], None]] = []
        self._last_dispatch_error: tuple[str, str, str] | None = None
        self._logged_live_fix = False
        set_current_position(initial_position)
        self._handler = MapRequestHandler(
            self._renderer_client,
            center=initial_position or GeoPoint(latitude_rad=0.0, longitude_rad=0.0),
            zoom_level=zoom_level,
            pitch_rad=pitch_rad,
            follow_enabled=follow_enabled,
            camera_initialized=initial_position is not None,
        )
        self._dispatcher = MessageDispatcher(
            ZeroMqSubscriber(LOCAL_SUBSCRIBER_ENDPOINT),
            error_handler=self._on_dispatch_error,
        )
        self._dispatcher.register(
            POSITION_STATE_TOPIC,
            decode_position_state,
            self._on_position_message,
        )
        self._dispatcher.register(
            MOTION_STATE_TOPIC,
            decode_motion_state,
            self._on_motion_message,
        )
        self._dispatcher.register(
            _MAP_CAMERA_MANUAL_TOPIC,
            lambda payload: payload,
            self._on_manual_camera_interaction,
        )
        self._aircraft_report: tuple[float, NativeAircraftCameraReport] | None = None
        self._aircraft_sequence = 0
        self._aircraft_generation: int | None = None
        self._aircraft_pending: tuple[int, float] | None = None
        self._dispatcher.register(
            AIRCRAFT_CAMERA_EVENT_TOPIC,
            decode_aircraft_camera_report,
            self._receive_aircraft_report,
        )
        self._course_reference: GeoPoint | None = initial_position
        self._motion_course_available = False
        self._moving = False
        self._filtered_bearing_rad: float | None = None
        self._marker_heading_rad: float | None = None
        self._motion_course_rad: float | None = None
        self._motion_speed_m_s: float | None = None
        self._motion_received_at = 0.0
        self._position_timestamp: tuple[int, int] | None = None
        self._motion_timestamp: tuple[int, int] | None = None
        self._closed = False

    @property
    def renderer_client(self) -> MapRendererClient:
        """Return the long-lived renderer client shared by map features."""
        return self._renderer_client

    @property
    def request_handler(self) -> MapRequestHandlerIf:
        """Return the semantic camera request interface."""
        return self._handler

    @property
    def current_position(self) -> GeoPoint | None:
        """Return the latest live or cached navigation position."""

        return self._current_position

    def _receive_aircraft_report(self, report: NativeAircraftCameraReport | None) -> None:
        if report is not None:
            self._aircraft_report = (time.monotonic(), report)

    def _fresh_aircraft_report(self) -> NativeAircraftCameraReport | None:
        report = self._aircraft_report
        return report[1] if report is not None and time.monotonic() - report[0] <= 2.5 else None

    @property
    def supports_aircraft_altitude(self) -> bool:
        """Detect capability from the running native renderer's heartbeat."""
        return self._fresh_aircraft_report() is not None

    @property
    def previously_reported_aircraft_altitude(self) -> bool:
        """Retain a capability hint while the native renderer is displaced by Cesium."""
        return self._aircraft_report is not None

    def borrow_aircraft_camera(self) -> None:
        self._aircraft_generation = None
        self._aircraft_pending = None
        self._handler.borrow_camera()

    def invalidate_aircraft_renderer(self) -> None:
        """Drop capabilities from the native process that just relinquished the map host."""
        self._aircraft_report = None
        self._aircraft_generation = None
        self._aircraft_pending = None

    def restore_aircraft_camera(self) -> None:
        self._aircraft_generation = None
        self._aircraft_pending = None
        self._handler.restore_camera()

    def render_aircraft_camera(self, frame: AircraftCameraFrame) -> str:
        """Deliver the pose or report an absent, restarted, or nonresponsive renderer."""
        eye = frame.position
        if abs(math.degrees(eye.latitude_rad)) > 85:
            return "The native aircraft camera exceeds MapLibre's latitude limit"
        if eye.altitude_m is not None and not 0 < eye.altitude_m <= 30000:
            return "Aircraft camera altitude is outside the native renderer range"
        zoom = 12.0 if eye.altitude_m is None else self._handler.zoom_level
        report = self._fresh_aircraft_report()
        now = time.monotonic()
        if report is None:
            if self._aircraft_generation is not None:
                return "Native aircraft camera connection was lost"
            if frame.position.altitude_m is not None:
                return "Native renderer has no altitude-aware camera"
            self._renderer_client.set_camera(
                math.degrees(frame.position.latitude_rad),
                math.degrees(frame.position.longitude_rad),
                zoom,
            )
            return ""
        if self._aircraft_generation not in (None, report.generation):
            return "Native renderer restarted"
        self._aircraft_generation = report.generation
        waiting = self._aircraft_pending
        if waiting is not None and report.applied < waiting[0]:
            if now - waiting[1] > 3:
                return "Native renderer did not apply the aircraft camera"
        else:
            self._aircraft_pending = (self._aircraft_sequence + 1, now)
        self._aircraft_sequence += 1
        self._renderer_client.set_aircraft_camera(frame, self._aircraft_sequence, zoom)
        return ""

    def refresh_renderer_position(self) -> None:
        """Replay the real live/cached vehicle marker after renderer replacement."""
        position = self._current_position
        if position is not None:
            heading = self._marker_heading_rad
            kwargs: _PositionReplayOptions = (
                {} if heading is None else {"heading_deg": math.degrees(heading)}
            )
            self._renderer_client.set_position(
                latitude=math.degrees(position.latitude_rad),
                longitude=math.degrees(position.longitude_rad),
                **kwargs,
            )

    def request_replay_map_presentation(self) -> None:
        """Replay the last observed Navigation camera without changing its zoom."""
        self._handler.refresh_renderer_state()
        self.refresh_renderer_position()

    def start(self) -> None:
        """Start receiving navigation position and motion updates."""
        self._dispatcher.start()

    def close(self) -> None:
        """Release subscriber and renderer-command resources."""
        if self._closed:
            return
        self._closed = True
        self._dispatcher.close()
        self._position_observers.clear()
        self._location_observers.clear()
        self._manual_camera_observers.clear()
        self._renderer_client.close()

    @staticmethod
    def _load_cached_center(
        cache_directory: Path,
        *,
        clock: Callable[[], datetime] = datetime.now,
        max_age_seconds: float = _MAX_CACHED_POSITION_AGE_SECONDS,
    ) -> GeoPoint | None:
        """Load the last valid position from the persistent position cache."""

        state = PositionSnapshotCache(PersistentCache(cache_directory)).load()
        if (
            state is None
            or not state.has_fix
            or state.latitude_rad is None
            or state.longitude_rad is None
        ):
            return None
        # Older adapters persisted local wall time. Honor explicit offsets when present.
        age_seconds = clock().timestamp() - state.received_at.timestamp()
        if not 0 <= age_seconds <= max_age_seconds:
            return None
        return GeoPoint(
            latitude_rad=state.latitude_rad,
            longitude_rad=state.longitude_rad,
            altitude_m=state.altitude_m,
        )

    def _on_position_message(self, message: PositionStateMessage) -> None:
        if self._closed:
            return
        data = message.data
        live_point = None
        if (
            not data.is_cached
            and data.fix_mode is not None
            and data.fix_mode >= 2
            and data.latitude_rad is not None
            and data.longitude_rad is not None
        ):
            live_point = GeoPoint(data.latitude_rad, data.longitude_rad, data.altitude_m)
        if getattr(self, "_location_observers", ()):
            snapshot = LocationSnapshot(
                live_point,
                message.timestamp.seconds + message.timestamp.nanoseconds / 1_000_000_000,
                data.accuracy_m,
                message.source,
                data.is_cached,
            )
            for location_observer in tuple(self._location_observers):
                try:
                    location_observer(snapshot)
                except Exception as error:
                    self._on_dispatch_error("location.observer", error)
        for observer in tuple(self._position_observers):
            try:
                observer(live_point)
            except Exception as error:
                self._on_dispatch_error("position.observer", error)
        if data.latitude_rad is None or data.longitude_rad is None:
            return
        if not (math.isfinite(data.latitude_rad) and math.isfinite(data.longitude_rad)):
            return
        stamp = (message.timestamp.seconds, message.timestamp.nanoseconds)
        if self._position_timestamp is not None and stamp <= self._position_timestamp:
            return
        self._position_timestamp = stamp
        if time.monotonic() - self._motion_received_at > 1.5:
            self._moving = False
            self._motion_course_available = False
            self._motion_course_rad = None
            self._motion_speed_m_s = None

        point = GeoPoint(
            latitude_rad=data.latitude_rad,
            longitude_rad=data.longitude_rad,
            altitude_m=data.altitude_m,
        )
        self._current_position = point
        set_current_position(point)

        # Derive course from position only with confirmed movement and no usable
        # motion course. Stationary GPS drift must not steer the camera, and two
        # independent bearing sources must not alternately steer it either.
        bearing_rad: float | None = None
        reference = self._course_reference
        if reference is None:
            self._course_reference = point
        else:
            separation_m = distance_m(reference, point)
            if separation_m >= _MIN_COURSE_POSITION_DELTA_M:
                if self._moving and not self._motion_course_available:
                    try:
                        course = initial_bearing_rad(reference, point)
                    except ValueError:
                        course = None
                    if course is not None:
                        self._marker_heading_rad = course
                        bearing_rad = self._filter_bearing(course)
                self._course_reference = point

        # Position and camera are deliberately separate renderer commands. The
        # renderer can animate the marker while the user pans or disables follow;
        # current_position and route guidance retain the authoritative GPS fix.
        self._renderer_client.set_position(
            latitude=math.degrees(data.latitude_rad),
            longitude=math.degrees(data.longitude_rad),
            heading_deg=(
                None if self._marker_heading_rad is None else math.degrees(self._marker_heading_rad)
            ),
            course_deg=(
                None if self._motion_course_rad is None else math.degrees(self._motion_course_rad)
            ),
            speed_m_s=self._motion_speed_m_s,
            smooth=not data.is_cached,
        )
        self._handler.update_follow_camera(point, bearing_rad)
        if live_point is not None and not getattr(self, "_logged_live_fix", False):
            self._logged_live_fix = True
            event(
                logging.getLogger("map_renderer.position"),
                logging.INFO,
                "position.received",
                "Map accepted its first live position",
                fix_mode=data.fix_mode,
                following=self._handler.follow_enabled,
            )

    def _on_dispatch_error(self, topic: str, error: Exception) -> None:
        key = (topic, type(error).__name__, str(error))
        if key == self._last_dispatch_error:
            return
        self._last_dispatch_error = key
        event(
            logging.getLogger("map_renderer.position"),
            logging.WARNING,
            "position.dispatch_failed",
            "Map position dispatch failed",
            topic=topic,
            exception_type=type(error).__name__,
            reason=str(error),
        )

    def observe_position(self, observer: Callable[[GeoPoint | None], None]) -> None:
        """Subscribe to live SI positions; None indicates unavailable/cached data.

        Consumers receive future fixes only, not a cached startup position.
        """
        self._position_observers.append(observer)

    def observe_location(self, observer: Callable[[LocationSnapshot], None]) -> None:
        """Supply timestamped location metadata for freshness and sharing policy."""
        self._location_observers.append(observer)
        if self._current_position is not None:
            observer(LocationSnapshot(self._current_position, source="cache", is_cached=True))

    def observe_manual_camera(self, observer: Callable[[], None]) -> None:
        """Notify subscribers when a gesture takes control of the native map."""
        self._manual_camera_observers.append(observer)

    def _on_manual_camera_interaction(self, _payload: object) -> None:
        """Suspend follow when the user directly manipulates the native map."""
        if self._closed:
            return
        if not self._handler.camera_borrowed:
            self._handler.request_follow(False)
        for observer in self._manual_camera_observers:
            observer()

    def _on_motion_message(self, message: MotionStateMessage) -> None:
        """Keep a followed map course-up while the vehicle is moving."""
        if self._closed:
            return
        data = message.data
        stamp = (message.timestamp.seconds, message.timestamp.nanoseconds)
        if self._motion_timestamp is not None and stamp <= self._motion_timestamp:
            return
        self._motion_timestamp = stamp
        self._motion_received_at = time.monotonic()
        speed_m_s = data.ground_speed_m_s
        self._moving = (
            speed_m_s is not None
            and not data.is_cached
            and math.isfinite(speed_m_s)
            and speed_m_s >= _MIN_COURSE_UP_SPEED_M_S
        )
        if not self._moving:
            self._motion_speed_m_s = None
            self._motion_course_rad = None
            self._motion_course_available = False
            # GPS drift is not a usable heading while stopped. Start the next
            # position-derived course at the latest fix rather than across a stop.
            self._course_reference = self._current_position
            return

        bearing_rad = data.course_rad
        # The published IMU heading is resettable/relative, not true north.
        # Only ground course is safe to use on a geographic map.
        if bearing_rad is None or not math.isfinite(bearing_rad):
            self._motion_course_rad = None
            self._motion_speed_m_s = None
            self._motion_course_available = False
            return

        self._motion_course_available = True
        self._motion_course_rad = bearing_rad % (2.0 * math.pi)
        self._motion_speed_m_s = speed_m_s
        self._marker_heading_rad = self._motion_course_rad
        filtered_bearing = self._filter_bearing(bearing_rad)
        if filtered_bearing is not None:
            self._handler.update_follow_bearing(filtered_bearing)

    def _filter_bearing(self, bearing_rad: float) -> float | None:
        """Suppress small course jitter and smooth real turns across north."""
        bearing_rad = self._normalize_angle(bearing_rad)
        current = self._filtered_bearing_rad
        if current is None:
            self._filtered_bearing_rad = bearing_rad
            return bearing_rad

        delta = self._angular_delta(current, bearing_rad)
        if abs(delta) < _COURSE_DEADBAND_RAD:
            return None

        filtered = self._normalize_angle(current + delta * _COURSE_SMOOTHING_FACTOR)
        self._filtered_bearing_rad = filtered
        return filtered

    @staticmethod
    def _normalize_angle(angle_rad: float) -> float:
        return angle_rad % (2.0 * math.pi)

    @staticmethod
    def _angular_delta(start_rad: float, end_rad: float) -> float:
        """Return the shortest signed angular difference from start to end."""
        return wrap_angle(end_rad - start_rad)
