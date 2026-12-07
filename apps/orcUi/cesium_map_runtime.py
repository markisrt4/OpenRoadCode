"""Serialize optional embedded Cesium exploration and native-map fallback."""

import logging
import math
import os
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from controllers.navigation.virtual_flight_controller import VirtualFlightController
from ui.navigation import GeoPoint, MapMarkerSelectionSourceIf
from ui.navigation.cesium_viewer_state import CesiumViewerState
from ui.navigation.map_layer_controls import MapLayerAction, MapLayerControls
from ui.navigation.map_platform_if import ExplorationCameraAction, MapPlatform, MapPlatformState
from ui.navigation.map_runtime_if import MapRuntimeState
from ui.navigation.poi_overlay_state import PoiOverlayState
from ui.navigation.route_overlay_state import RouteOverlayState
from ui.navigation.virtual_flight_if import FlightAction, VirtualFlightFrame

_PLATFORMS = (MapPlatform.MAPLIBRE, MapPlatform.CESIUM)


class CesiumMapRuntime(MapMarkerSelectionSourceIf):
    def __init__(self, native, viewer, *, initial_view=None):
        self._native, self._viewer = native, viewer
        self._platforms = (
            (MapPlatform.MAPLIBRE,) if os.environ.get("ORC_NO_OPENGL") == "1" else _PLATFORMS
        )
        self._initial_view = initial_view or (
            lambda: CesiumViewerState(
                GeoPoint(0.0, 0.0),
                label="3D map",
                destination_marker_visible=False,
            )
        )
        self._view = None
        self._retained_view = None
        self._retained_host = None
        self._position = None
        self._last_position = None
        self._prewarm_pending = False
        self._position_received = 0.0
        self._position_revision = 0
        self._poll_timeouts = 0
        self._sent_position = None
        self._poi_overlay = PoiOverlayState()
        self._sent_poi_overlay = None
        self._poi_selections = deque(maxlen=16)
        self._route_overlay = RouteOverlayState()
        self._sent_route_overlay = None
        self._flight = VirtualFlightController()
        self._sent_flight: VirtualFlightFrame | None = None
        self._follow_enabled = True
        self._lock = threading.RLock()
        self._state = MapPlatformState(available_platforms=self._platforms)
        self._host = None
        self._size = (800, 600)
        self._generation = 0
        self._closed = False
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cesium-map")
        self._stop_tick = threading.Event()
        self._ticker = threading.Thread(
            target=self._tick_loop, name="cesium-map-watch", daemon=True
        )
        self._ticker.start()

    @property
    def state(self):
        with self._lock:
            return self._state

    def set_theme(self, mode):
        self._native.set_theme(mode)

    def resize(self, width, height, owner_window_id):
        with self._lock:
            self._size = (max(1, width), max(1, height))

    def launch(self, parent_window_id):
        with self._lock:
            if self._closed:
                return
            self._host = parent_window_id
            platform = self._state.requested
        if platform is MapPlatform.MAPLIBRE:
            try:
                self._native.launch(parent_window_id)
                if os.environ.get("ORC_CESIUM_PREWARM") == "1":
                    with self._lock:
                        if MapPlatform.CESIUM in self._platforms:
                            self._schedule_prewarm()
            except (OSError, RuntimeError) as error:
                with self._lock:
                    self._state = replace(
                        self._state, error=str(error), status=f"Map unavailable: {error}"
                    )
        else:
            self.request_platform(platform)

    def _schedule_prewarm(self):
        """Schedule only after a usable position and native host exist."""
        if (
            os.environ.get("ORC_CESIUM_PREWARM") == "1"
            and MapPlatform.CESIUM in self._platforms
            and self._host is not None
            and self._last_position is not None
            and self._state.requested is MapPlatform.MAPLIBRE
            and not self._state.busy
            and self._retained_view is None
            and not self._prewarm_pending
        ):
            self._prewarm_pending = True
            self._worker.submit(self._run_prewarm, self._generation)

    def _run_prewarm(self, generation):
        try:
            self._prewarm(generation)
        finally:
            with self._lock:
                self._prewarm_pending = False

    def _prewarm(self, generation):
        """Prepare a retained browser without stopping the native renderer."""
        with self._lock:
            if not self._current(generation) or self._retained_view is not None:
                return
            host, size = self._host, self._size
            view = self._view or (
                CesiumViewerState(
                    self._last_position, label="3D map", destination_marker_visible=False
                )
                if self._last_position is not None
                else self._initial_view()
            )
        started = time.monotonic()
        try:
            self._viewer.open(view, host, size, lambda: self._current(generation))
            if not self._current(generation):
                self._close_viewer()
                return
            self._viewer.suspend()
            with self._lock:
                if self._current(generation):
                    self._view = view
                    self._retained_view, self._retained_host = view, host
            logging.getLogger(__name__).info(
                "Cesium prewarm completed in %.2f seconds", time.monotonic() - started
            )
        except Exception:
            logging.getLogger(__name__).exception("Cesium prewarm failed")
            self._close_viewer()

    def request_explore(self, state):
        if not isinstance(state, CesiumViewerState):
            raise TypeError("3D exploration requires CesiumViewerState")
        with self._lock:
            if self._closed or self._host is None:
                raise RuntimeError("Open Navigation before exploring the 3D map")
            if MapPlatform.CESIUM not in self._platforms:
                raise RuntimeError("3D map intentionally disabled")
            self._view = state
            self._follow_enabled = False
            self.request_platform(MapPlatform.CESIUM)

    def request_platform(self, platform):
        platform = MapPlatform(platform)
        if platform not in _PLATFORMS:
            raise ValueError("This prototype supports MapLibre and the local 3D map")
        with self._lock:
            if self._closed or self._host is None:
                return
            if platform not in self._platforms:
                self._state = replace(self._state, status="3D map intentionally disabled")
                return
            if platform is not MapPlatform.CESIUM:
                self._flight.request(FlightAction.STOP)
            if platform is MapPlatform.CESIUM and self._view is None:
                self._view = (
                    CesiumViewerState(
                        self._last_position,
                        label="3D map",
                        destination_marker_visible=False,
                    )
                    if self._last_position is not None
                    else self._initial_view()
                )
            self._generation += 1
            generation = self._generation
            self._state = replace(
                self._state,
                requested=platform,
                busy=True,
                error="",
                status=f"Opening {platform.value}…",
            )
            self._worker.submit(self._select, platform, generation)

    def request_retry(self):
        self.request_platform(self.state.requested)

    @property
    def flight_frame(self) -> VirtualFlightFrame | None:
        with self._lock:
            return self._flight.frame

    def request_flight(self, action: FlightAction) -> None:
        with self._lock:
            if self._closed or self._host is None:
                return
            if action is FlightAction.START:
                if (
                    self._state.active is MapPlatform.CESIUM
                    and not self._state.busy
                    and self._flight.frame is None
                ):
                    self._flight.start(self._position or self._view.destination)
            else:
                self._flight.request(action)

    def request_chase(self):
        self.request_follow(True)

    def request_camera(self, action):
        action = ExplorationCameraAction(action)
        with self._lock:
            if self._closed or self._state.busy or self._state.active is not MapPlatform.CESIUM:
                return
            if action is ExplorationCameraAction.RECENTER:
                self._follow_enabled = True
            elif action not in (ExplorationCameraAction.ZOOM_IN, ExplorationCameraAction.ZOOM_OUT):
                self._follow_enabled = False
            self._state = replace(self._state, follow_enabled=self._follow_enabled)
            self._worker.submit(self._camera, action, self._generation)

    def update_position(self, position):
        if position is not None and (
            not isinstance(position, GeoPoint)
            or not math.isfinite(position.latitude_rad)
            or not math.isfinite(position.longitude_rad)
            or abs(position.latitude_rad) > math.pi / 2
            or abs(position.longitude_rad) > math.pi
        ):
            raise ValueError("Invalid vehicle position")
        with self._lock:
            if self._closed:
                return
            self._position = position
            if position is not None:
                self._last_position = position
            self._position_received = time.monotonic()
            self._position_revision += 1
            self._schedule_prewarm()

    def update_poi_overlay(self, state):
        if not isinstance(state, PoiOverlayState):
            raise TypeError("3D POI overlay requires PoiOverlayState")
        with self._lock:
            if self._closed:
                return
            self._poi_overlay = state
            generation = self._generation
            active = self._state.active is MapPlatform.CESIUM and not self._state.busy
        if active:
            self._worker.submit(self._send_poi_overlay, generation)

    def poll_selected_marker_id(self):
        with self._lock:
            return self._poi_selections.popleft() if self._poi_selections else None

    def update_route_overlay(self, state):
        if not isinstance(state, RouteOverlayState):
            raise TypeError("3D route overlay requires RouteOverlayState")
        with self._lock:
            if self._closed:
                return
            self._route_overlay = state
            generation = self._generation
            active = self._state.active is MapPlatform.CESIUM and not self._state.busy
        if active:
            self._worker.submit(self._send_route_overlay, generation)

    def _send_route_overlay(self, generation):
        with self._lock:
            if not self._current(generation):
                return
            state = self._route_overlay
        if state != self._sent_route_overlay:
            try:
                self._viewer.update_route_overlay(state)
                self._sent_route_overlay = state
            except (OSError, RuntimeError, ValueError, TypeError) as error:
                with self._lock:
                    if self._current(generation):
                        self._state = replace(self._state, status=f"3D route unavailable: {error}")

    def _send_poi_overlay(self, generation):
        with self._lock:
            if not self._current(generation):
                return
            state = self._poi_overlay
        if state != self._sent_poi_overlay:
            try:
                self._viewer.update_poi_overlay(state)
                self._sent_poi_overlay = state
            except (OSError, RuntimeError, ValueError, TypeError) as error:
                with self._lock:
                    if self._current(generation):
                        self._state = replace(self._state, status=f"3D POIs unavailable: {error}")

    def request_follow(self, enabled):
        if type(enabled) is not bool:
            raise TypeError("Follow enabled must be a boolean")
        with self._lock:
            if self._closed:
                return
            self._follow_enabled = enabled
            self._state = replace(self._state, follow_enabled=enabled)

    def _send_position(self, generation):
        with self._lock:
            if not self._current(generation):
                return
            point = self._position if time.monotonic() - self._position_received <= 10 else None
            follow = self._follow_enabled
            key = (self._position_revision if point is not None else None, follow)
        if key != self._sent_position:
            self._viewer.update_position(point, follow)
            self._sent_position = key
        with self._lock:
            if not self._current(generation) or self._follow_enabled != follow:
                return
            self._state = replace(
                self._state,
                follow_enabled=follow,
                position_available=point is not None,
                status="Waiting for live vehicle position"
                if follow and point is None
                else "3D map · vehicle follow"
                if follow
                else "3D map · exploration",
            )

    def _camera(self, action, generation):
        if not self._current(generation) or self.flight_frame is not None:
            return
        try:
            if action is ExplorationCameraAction.RECENTER:
                self._poll_timeouts = 0
                self._sent_position = None
                self._send_position(generation)
                if self._state.position_available:
                    return
            self._viewer.request_camera(action)
        except Exception as error:
            with self._lock:
                if self._current(generation):
                    self._state = replace(self._state, status=f"3D camera unavailable: {error}")

    def request_layer(self, action):
        action = MapLayerAction(action)
        with self._lock:
            if self._closed or self._state.busy or self._state.active is not MapPlatform.CESIUM:
                return
            self._worker.submit(self._layer, action, self._generation)

    def _layer(self, action, generation):
        if not self._current(generation):
            return
        try:
            self._viewer.request_layer(action)
        except Exception as error:
            with self._lock:
                if self._current(generation):
                    self._state = replace(self._state, status=f"Map layer unavailable: {error}")

    def _current(self, generation):
        with self._lock:
            return not self._closed and self._host is not None and generation == self._generation

    def _select(self, platform, generation):
        if not self._current(generation):
            return
        try:
            if platform is MapPlatform.CESIUM:
                self._native.stop()
                resumed = False
                if self._retained_view == self._view and self._retained_host == self._host:
                    try:
                        self._viewer.resume(self._size)
                        resumed = True
                    except (OSError, RuntimeError):
                        self._close_viewer()
                if not resumed:
                    self._close_viewer()
                    self._viewer.open(
                        self._view, self._host, self._size, lambda: self._current(generation)
                    )
                if not self._current(generation):
                    self._close_viewer()
                    return
                self._retained_view, self._retained_host = self._view, self._host
                self._sent_position = None
                self._sent_flight = None
                self._sent_poi_overlay = None
                self._sent_route_overlay = None
                self._send_poi_overlay(generation)
                self._send_route_overlay(generation)
            elif self._current(generation):
                if self._retained_view is not None:
                    try:
                        if self._sent_flight is not None:
                            self._viewer.update_flight(None)
                        self._viewer.suspend()
                    except (OSError, RuntimeError):
                        self._close_viewer()
                else:
                    self._close_viewer()
                self._native.launch(self._host)
            with self._lock:
                if self._current(generation):
                    self._state = MapPlatformState(
                        platform,
                        platform,
                        False,
                        "3D map · vehicle follow" if platform is MapPlatform.CESIUM else "MapLibre",
                        available_platforms=self._platforms,
                        follow_enabled=self._follow_enabled,
                    )
        except Exception as error:
            if platform is MapPlatform.MAPLIBRE:
                with self._lock:
                    if self._current(generation):
                        self._state = MapPlatformState(
                            status=f"Map unavailable: {error}",
                            available_platforms=self._platforms,
                            error=str(error),
                        )
                return
            try:
                self._close_viewer()
            finally:
                if self._current(generation):
                    self._fallback(generation, f"3D map unavailable: {error}")

    def _close_viewer(self):
        self._retained_view = self._retained_host = None
        self._viewer.close()

    def _fallback(self, generation, status):
        if not self._current(generation):
            return
        logging.getLogger(__name__).warning("3D map returned to Map: %s", status)
        map_error = ""
        try:
            self._native.launch(self._host)
        except (OSError, RuntimeError) as error:
            status += f"; MapLibre failed: {error}"
            map_error = str(error)
        with self._lock:
            if self._current(generation):
                self._flight.request(FlightAction.STOP)
                self._state = MapPlatformState(
                    status=status, available_platforms=self._platforms, error=map_error
                )

    def _tick_loop(self):
        pending = None
        while not self._stop_tick.wait(0.1 if self.flight_frame is not None else 0.5):
            with self._lock:
                if self._closed:
                    return
                if self._host is not None and not self._state.busy:
                    if pending is None or pending.done():
                        pending = self._worker.submit(self._tick, self._generation)

    def _tick(self, generation):
        if not self._current(generation):
            return
        if self.state.active is MapPlatform.MAPLIBRE:
            health = self._native.state
            if isinstance(health, MapRuntimeState):
                with self._lock:
                    if self._current(generation):
                        if health.error:
                            self._state = replace(
                                self._state,
                                error=health.error,
                                status=f"Map unavailable: {health.error}",
                            )
                        elif health.running and self._state.error:
                            self._state = replace(self._state, error="", status="MapLibre")
            return
        try:
            if not self._viewer.tick(self._size):
                self._close_viewer()
                self._fallback(generation, "MapLibre")
            else:
                if self._viewer.consume_manual_camera() is True and self.flight_frame is None:
                    self.request_follow(False)
                marker_id = self._viewer.consume_poi_selection()
                if isinstance(marker_id, str) and marker_id:
                    with self._lock:
                        if self._current(generation):
                            self._poi_selections.append(marker_id)
                with self._lock:
                    actions = self._viewer.consume_flight_actions() if self._flight.frame else ()
                    for action in actions:
                        self._flight.request(action)
                    now = time.monotonic()
                    frame = self._flight.tick(now)
                changed = frame != self._sent_flight
                if changed:
                    self._viewer.update_flight(frame)
                    self._sent_flight = frame
                    self._sent_position = None
                if frame is None:
                    self._send_position(generation)
                else:
                    self._flight.record_delivery(
                        now, frame, changed=changed, queue_depth=len(actions)
                    )
                layers = self._viewer.layer_controls
                if isinstance(layers, MapLayerControls):
                    with self._lock:
                        if self._current(generation):
                            self._state = replace(self._state, layer_controls=layers)
                self._poll_timeouts = 0
        except Exception as error:
            if isinstance(error, TimeoutError) and self._current(generation):
                self._poll_timeouts += 1
                if self._poll_timeouts < 3:
                    with self._lock:
                        if self._current(generation):
                            self._state = replace(
                                self._state, status="3D map busy · retrying browser connection…"
                            )
                    return
            try:
                self._close_viewer()
            finally:
                self._fallback(generation, f"3D map unavailable: {error}")

    def stop(self):
        with self._lock:
            if self._closed:
                return
            self._generation += 1
            self._host = None
            self._flight.request(FlightAction.STOP)
            self._state = MapPlatformState(available_platforms=self._platforms)
            cleanup = self._worker.submit(self._close_viewer)
        try:
            cleanup.result()
        finally:
            self._native.stop()

    def close(self):
        with self._lock:
            if self._closed:
                return
        try:
            self.stop()
        finally:
            with self._lock:
                self._closed = True
            self._stop_tick.set()
            self._ticker.join(timeout=2)
            self._worker.shutdown(wait=True, cancel_futures=True)
