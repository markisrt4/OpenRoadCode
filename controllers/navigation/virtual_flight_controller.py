"""Advance an interactive flight without changing authoritative navigation."""

import math
import time
from dataclasses import replace

from navigationforge.flight_simulation import advance_turn
from navigationforge.geospatial import AltitudeReference
from navigationforge.geospatial import GeoPoint as FlightPoint

from controllers.navigation.virtual_flight_diagnostics import VirtualFlightDiagnostics
from ui.navigation import GeoPoint
from ui.navigation.virtual_flight_if import FlightAction, FlightView, VirtualFlightFrame

_VIEWS = tuple(FlightView)


class VirtualFlightController:
    """A caller-owned clock drives a constant-rate turn with bounded catch-up."""

    def __init__(self) -> None:
        self.frame: VirtualFlightFrame | None = None
        self._initial: VirtualFlightFrame | None = None
        self._last_s: float | None = None
        self._diagnostics = VirtualFlightDiagnostics()

    def start(self, origin: GeoPoint) -> None:
        point = GeoPoint(origin.latitude_rad, origin.longitude_rad, 1500.0)
        self._diagnostics = VirtualFlightDiagnostics()
        self._initial = VirtualFlightFrame(point)
        self.frame = self._initial
        self._last_s = None

    def request(self, action: FlightAction) -> None:
        frame = self.frame
        if action is FlightAction.STOP:
            self.frame = self._initial = None
            self._last_s = None
        elif frame is not None:
            if action is FlightAction.RESET:
                self.frame = self._initial
                self._last_s = None
            elif action is FlightAction.PAUSE:
                self.frame = replace(frame, paused=not frame.paused)
                self._last_s = None
            elif action is FlightAction.CAMERA:
                self.frame = replace(
                    frame, view=_VIEWS[(_VIEWS.index(frame.view) + 1) % len(_VIEWS)]
                )
            elif action is FlightAction.STRAIGHT:
                self.frame = replace(frame, turn_rad_s=0.0, climb_m_s=0.0)
            elif action in (FlightAction.FASTER, FlightAction.SLOWER):
                delta = 5.0 if action is FlightAction.FASTER else -5.0
                self.frame = replace(
                    frame, speed_m_s=max(20.0, min(110.0, frame.speed_m_s + delta))
                )
            elif action in (FlightAction.LEFT, FlightAction.RIGHT):
                rate = math.radians(-8 if action is FlightAction.LEFT else 8)
                self.frame = replace(frame, turn_rad_s=rate)
            elif action in (FlightAction.CLIMB, FlightAction.DESCEND):
                self.frame = replace(frame, climb_m_s=8.0 if action is FlightAction.CLIMB else -8.0)

    def tick(self, now_s: float) -> VirtualFlightFrame | None:
        frame = self.frame
        previous = self._last_s
        self._last_s = now_s
        if frame is None or frame.paused or previous is None:
            return frame
        elapsed = min(0.25, max(0.0, now_s - previous))
        point = advance_turn(
            FlightPoint(
                frame.position.latitude_rad,
                frame.position.longitude_rad,
                frame.position.altitude_m,
                AltitudeReference.ELLIPSOID,
            ),
            course_rad=frame.course_rad,
            speed_m_s=frame.speed_m_s,
            climb_m_s=frame.climb_m_s,
            turn_rad_s=frame.turn_rad_s,
            elapsed_s=elapsed,
        )
        self.frame = replace(
            frame,
            position=GeoPoint(point.latitude_rad, point.longitude_rad, point.altitude_m),
            course_rad=(frame.course_rad + frame.turn_rad_s * elapsed) % math.tau,
        )
        return self.frame

    def record_delivery(
        self, sampled_s: float, frame: VirtualFlightFrame, *, changed: bool, queue_depth: int
    ) -> None:
        self._diagnostics.record(
            sampled_s,
            time.monotonic() if changed else None,
            moving=not frame.paused,
            queue_depth=queue_depth,
        )
