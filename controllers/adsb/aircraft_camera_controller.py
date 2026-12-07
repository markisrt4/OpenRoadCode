# SPDX-License-Identifier: MIT
"""Adapt the selected ADS-B target to a geographic chase camera."""

from dataclasses import replace
from math import isfinite

from navigationforge.aviation import estimate_from_samples
from navigationforge.camera import CameraPose, chase_pose
from navigationforge.tracked_object_session import TrackedObjectSession

from controllers.adsb.aircraft_motion_adapter import aircraft_motion
from ui.adsb.aircraft_overlay_state import AircraftOverlayState


class AircraftCameraController:
    """Own one selected track on the caller's local monotonic clock."""

    def __init__(self) -> None:
        self._session = TrackedObjectSession(estimate_attitude=estimate_from_samples)
        self._target: str | None = None
        self._source_time: float | None = None

    def update(self, state: AircraftOverlayState, now_s: float) -> CameraPose | None:
        """Return a fresh chase camera or release control to the caller."""
        target = next(
            (item for item in state.aircraft if item.icao.upper() == state.follow_icao), None
        )
        sample = aircraft_motion(target) if state.enabled and target is not None else None
        if target is None or sample is None:
            self._session.stop()
            self._target = None
            self._source_time = None
            return None

        if self._target != sample.object_id:
            self._session.select(sample.source_id, sample.object_id)
            self._target = sample.object_id
            self._source_time = None
        if self._source_time is None or sample.timestamp_s > self._source_time:
            self._source_time = sample.timestamp_s
            # Source timestamps can be elapsed receiver time. Stamp each new
            # observation once on the same local clock used for prediction.
            self._session.update(replace(sample, timestamp_s=now_s))

        estimate = self._session.pose(now_s)
        if estimate is None or target.heading_rad is None or not isfinite(target.heading_rad):
            return None
        position = estimate.sample.position
        if position.altitude_m is None:
            return None
        return chase_pose(position, target.heading_rad)
