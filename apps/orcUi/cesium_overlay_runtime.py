"""Retain and deliver overlays on the embedded map worker."""

from dataclasses import replace

from ui.navigation.map_platform_if import MapPlatform
from ui.navigation.poi_overlay_state import PoiOverlayState
from ui.navigation.route_overlay_state import RouteOverlayState


class CesiumOverlayRuntimeMixin:
    """Maintain route and POI overlays independently of camera changes."""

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
