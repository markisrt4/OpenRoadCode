"""Prepare the optional Cesium viewer on the existing map worker."""

import logging
import os
import time
from dataclasses import replace

from ui.navigation.cesium_viewer_state import CesiumViewerState
from ui.navigation.map_platform_if import MapPlatform


class CesiumPrewarmMixin:
    def _launch_native(self, parent_window_id):
        try:
            self._native.launch(parent_window_id)
            with self._lock:
                self._schedule_prewarm()
        except (OSError, RuntimeError) as error:
            with self._lock:
                self._state = replace(
                    self._state, error=str(error), status=f"Map unavailable: {error}"
                )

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

        def still_needed() -> bool:
            with self._lock:
                return self._current(generation) or (
                    not self._closed
                    and self._host == host
                    and self._generation == generation + 1
                    and self._state.requested is MapPlatform.CESIUM
                    and self._view == view
                )

        started = time.monotonic()
        try:
            self._viewer.open(view, host, size, still_needed)
            if not still_needed():
                self._close_viewer()
                return
            self._viewer.suspend()
            with self._lock:
                adopted = still_needed()
                if adopted:
                    self._view = view
                    self._retained_view, self._retained_host = view, host
            if not adopted:
                self._close_viewer()
                return
            logging.getLogger(__name__).info(
                "Cesium prewarm completed in %.2f seconds", time.monotonic() - started
            )
        except Exception:
            logging.getLogger(__name__).exception("Cesium prewarm failed")
            self._close_viewer()

    def _close_viewer(self):
        self._retained_view = self._retained_host = None
        self._sent_aircraft_frame = None
        self._viewer.close()
