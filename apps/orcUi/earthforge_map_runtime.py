# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Owner-thread MapLibre presentation into an application-owned X11 drawable."""

from __future__ import annotations

import logging
import math
import os
import time
from collections.abc import Callable
from threading import get_ident
from typing import Protocol

from apps.orcUi.earthforge_command_publisher import CameraSurface, EarthForgeCommandPublisher
from ui.navigation.map_runtime_if import MapRuntimeIf, MapRuntimeState
from ui.navigation.map_ui_if import GeoPoint
from ui.navigation.navigation_places_request_handler_if import NavigationCameraState
from ui.theme import ThemeMode

_LOG = logging.getLogger(__name__)
_PERIOD = 1 / 60


class _Surface(CameraSurface, Protocol):
    """! @brief Native camera surface with presentation and cleanup operations."""

    def render(self, now: float) -> bool:
        """! @brief Present a frame at the supplied monotonic time.
        @param self Instance owning this operation.
        @param now Monotonic timestamp in seconds.
        @return Whether presentation succeeded.
        """
        ...

    def close(self) -> None:
        """! @brief Release native surface resources.
        @param self Instance owning this operation.
        """
        ...


class EarthForgeMapRuntime(MapRuntimeIf):
    """! @brief Construct with the publisher on the Tk thread. Stop before destroying the host."""

    def __init__(
        self,
        publisher: EarthForgeCommandPublisher,
        *,
        map_pack: str,
        initial_view: tuple[float, float, float],
        replay: Callable[[], None],
        after: Callable[[int, Callable[[], None]], str],
        after_cancel: Callable[[str], None],
        surface_factory: Callable[[int, str, float, float, float], _Surface] | None = None,
        drain_deferred: Callable[[], int] | None = None,
    ) -> None:
        """! @brief Initialize owner-thread rendering and retained camera replay.
        @param self Runtime instance.
        @param publisher Owner-thread command ingress.
        @param map_pack Native map pack path.
        @param initial_view Bootstrap longitude, latitude and zoom.
        @param replay Callback restoring controller commands.
        @param after Schedule a frame callback in milliseconds.
        @param after_cancel Cancel a scheduled callback by token.
        @param surface_factory Optional native surface constructor.
        @param drain_deferred Optional deferred resource cleanup callback.
        """
        self._owner = get_ident()
        self._publisher = publisher
        self._pack = map_pack
        self._view = initial_view
        self._retained_camera: tuple[tuple[float, float, float, float, float], bool] | None = None
        self._replay = replay
        self._after = after
        self._cancel = after_cancel
        self._factory = surface_factory
        self._drain = drain_deferred
        self._state = MapRuntimeState()
        self._surface: _Surface | None = None
        self._drawable: int | None = None
        self._pending: str | None = None
        self._attached = False
        self._generation = 0
        self._deadline = 0.0

    in_process = True

    @property
    def state(self) -> MapRuntimeState:
        """! @brief Return the current runtime status.
        @param self Instance owning this operation.
        @return Current runtime status.
        """
        return self._state

    def observe_camera(self) -> NavigationCameraState | None:
        """! @brief Drain commands and return the current camera in navigation units, if attached.
        @param self Instance owning this operation.
        @return Current camera snapshot or None when detached.
        """
        self._check_owner()
        if self._surface is None:
            return None
        self._publisher.drain()
        lon, lat, zoom, bearing, pitch = self._surface.view()
        return NavigationCameraState(
            GeoPoint(latitude_rad=math.radians(lat), longitude_rad=math.radians(lon)),
            zoom,
            math.radians(bearing),
            math.radians(pitch),
        )

    def observe_follow(self) -> bool:
        """! @brief Return the current owner-thread follow state.
        @param self Instance owning this operation.
        @return Whether following is enabled.
        """
        self._check_owner()
        return self._publisher.follow_enabled

    def _check_owner(self) -> None:
        if get_ident() != self._owner:
            raise RuntimeError("EarthForge map runtime requires the owner thread")

    def set_theme(self, mode: ThemeMode) -> None:
        """! @brief Report unsupported native theme changes at debug level.
        @param self Instance owning this operation.
        @param mode Requested theme mode.
        """
        self._check_owner()
        _LOG.debug("EarthForge NativeSurface does not support theme changes (%s)", mode)

    def launch(self, parent_window_id: int) -> None:
        """! @brief Attach and render into the requested drawable on the owner thread.
        @param self Instance owning this operation.
        @param parent_window_id X11 drawable identifier.
        """
        self._check_owner()
        if os.getenv("ORC_NO_NATIVE_MAP") == "1" or os.getenv("ORC_NO_OPENGL") == "1":
            self.stop()
            return
        if self._drawable == parent_window_id:
            return
        if self._drawable is not None:
            self.stop()
            if self._state.error:
                return

        self._generation += 1
        generation = self._generation
        self._drawable = parent_window_id
        try:
            if parent_window_id <= 0:
                raise ValueError("Invalid EarthForge drawable")
            factory = self._factory
            if factory is None:
                import _earthforge_surface as native

                factory = native.NativeSurface
                if self._drain is None:
                    self._drain = native.drain_deferred_surfaces
            surface = factory(parent_window_id, self._pack, *self._view)
            self._surface = surface
            self._publisher.attach(surface)
            self._attached = True
            self._replay()
            if self._retained_camera is not None:
                self._publisher.drain(limit=1024)
                self._publisher.restore_camera(*self._retained_camera)
            if generation != self._generation:
                return
            self._state = MapRuntimeState(running=True)
            self._deadline = time.monotonic()
            self._frame(generation)
        except Exception as error:
            if generation == self._generation:
                self._release(error)

    def _frame(self, generation: int) -> None:
        self._check_owner()
        surface = self._surface
        if generation != self._generation or surface is None:
            return
        self._pending = None
        try:
            self._publisher.drain()
            if not surface.render(time.monotonic()):
                raise RuntimeError("EarthForge render failed")
            if generation != self._generation:
                return
            # Account for render time and drop missed frames without queuing catch-up work.
            now = time.monotonic()
            self._deadline = max(self._deadline + _PERIOD, now)
            delay = max(1, round((self._deadline - now) * 1000))
            self._pending = self._after(delay, lambda: self._frame(generation))
        except Exception as error:
            if generation == self._generation:
                self._release(error)

    def stop(self) -> None:
        """! @brief Release the active drawable and invalidate scheduled frames.
        @param self Instance owning this operation.
        """
        self._check_owner()
        if self._drawable is not None:
            self._release()

    def _release(self, failure: Exception | None = None) -> None:
        """Invalidate first and attempt every cleanup step even if cancellation fails."""
        self._generation += 1
        self._drawable = None
        pending, self._pending = self._pending, None
        surface, self._surface = self._surface, None
        attached, self._attached = self._attached, False
        errors: list[str] = []

        def attempt(action: Callable[[], object]) -> None:
            try:
                action()
            except Exception as error:
                errors.append(str(error) or type(error).__name__)

        if failure is not None:
            errors.append(str(failure) or type(failure).__name__)
        if pending is not None:
            attempt(lambda: self._cancel(pending))
        if attached and surface is not None and failure is None:

            def retain_camera() -> None:
                self._publisher.drain(limit=1024)
                self._retained_camera = (surface.view(), self._publisher.follow_enabled)

            attempt(retain_camera)
        if attached:
            attempt(self._publisher.detach)
        if surface is not None:
            attempt(surface.close)
        if self._drain is not None:
            attempt(self._drain)
        self._state = MapRuntimeState(error="; ".join(errors))
        if errors:
            _LOG.error("EarthForge map runtime: %s", self._state.error)
