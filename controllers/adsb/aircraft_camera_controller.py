# SPDX-License-Identifier: MIT
"""Borrow the navigation view for a single ADS-B track."""

import math
from collections.abc import Callable
from dataclasses import replace
from time import monotonic

from navigationforge.aviation import estimate_attitude, estimate_from_samples
from navigationforge.camera import chase_pose, cockpit_pose, orbit_pose
from navigationforge.kinematics import MotionSample, Provenance
from navigationforge.tracking import ObjectTrack

from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.navigation import GeoPoint
from ui.navigation.aircraft_camera_if import (
    AircraftCameraBackend,
    AircraftCameraFrame,
    AircraftCameraMode,
    AircraftCameraOption,
    AircraftCameraState,
)

from .aircraft_motion_adapter import aircraft_motion


class AircraftCameraController:
    def __init__(self, backend: AircraftCameraBackend, *, clock: Callable[[], float] = monotonic):
        self._backend = backend
        self._clock = clock
        self._track = ObjectTrack()
        self._mode: AircraftCameraMode | None = None
        self._sample: MotionSample | None = None
        self._producer_stamp: float | None = None
        self._clock_offset = 0.0
        self._started = 0.0
        self._status = ""

    def observe(self, aircraft: AircraftPoint | None) -> None:
        sample = None
        if aircraft is not None and not aircraft.stale:
            kind = "simulated-adsb" if aircraft.simulated else "adsb"
            source = f"{kind}:{aircraft.publisher_id}" if aircraft.publisher_id else kind
            sample = aircraft_motion(aircraft, source_id=source)
        if sample is None:
            self.stop("Aircraft telemetry unavailable" if self._mode else "")
            self._track = ObjectTrack()
            self._sample = self._producer_stamp = None
            return
        current = self._sample
        if current is None or (current.source_id, current.object_id) != (
            sample.source_id,
            sample.object_id,
        ):
            self.stop()
            self._track = ObjectTrack()
            self._producer_stamp = None
            self._sample = None
        if self._producer_stamp is not None and sample.timestamp_s <= self._producer_stamp:
            return
        now = self._clock()
        if self._producer_stamp is None:
            self._clock_offset = now - sample.timestamp_s
        self._producer_stamp = sample.timestamp_s
        # Producer time establishes ordering; the local clock owns freshness.
        normalized = replace(
            sample,
            timestamp_s=min(now, sample.timestamp_s + self._clock_offset),
        )
        if self._sample is not None and 0 < normalized.timestamp_s - self._sample.timestamp_s <= 10:
            normalized = estimate_from_samples(self._sample, normalized)
        if self._track.update(normalized):
            self._sample = normalized

    def _limit(self, mode: AircraftCameraMode) -> str:
        sample = self._sample
        if sample is None or self._clock() - sample.timestamp_s > 10:
            return "Waiting for a fresh aircraft position"
        if mode is not AircraftCameraMode.OVERHEAD:
            if sample.position.altitude_m is None:
                return "Aircraft altitude is unavailable"
            if (
                sample.velocity_m_s is None
                or math.hypot(sample.velocity_m_s.x, sample.velocity_m_s.y) <= 0
            ):
                return "Aircraft track or speed is unavailable"
        return self._backend.aircraft_camera_limit(mode)

    @property
    def state(self) -> AircraftCameraState:
        return AircraftCameraState(
            self._mode,
            tuple(AircraftCameraOption(mode, self._limit(mode)) for mode in AircraftCameraMode),
            self._status,
        )

    def request(self, mode: AircraftCameraMode | None) -> None:
        if mode is None:
            self.stop()
            return
        reason = self._limit(mode)
        if reason:
            self._status = reason
            return
        if mode is self._mode:
            return
        self._backend.begin_aircraft_camera(mode)
        self._mode = mode
        self._started = self._clock()
        self._status = ""

    def stop(self, reason: str = "") -> None:
        if self._mode is not None:
            self._mode = None
            self._backend.end_aircraft_camera()
        self._status = reason

    def tick(self) -> None:
        mode = self._mode
        if mode is None:
            return
        now = self._clock()
        latest = self._sample
        estimate = (
            self._track.estimate(now) if latest is not None and latest.timestamp_s <= now else None
        )
        if estimate is None or estimate.stale:
            self.stop("Aircraft telemetry expired")
            return
        cursor = max(self._track.history[0].timestamp_s, now - 0.65)
        if latest is not None and cursor <= latest.timestamp_s:
            sample = self._track.sample_at(cursor) or estimate.sample
        else:
            delayed = self._track.estimate(cursor)
            sample = delayed.sample if delayed is not None else estimate.sample
        frame = camera_frame(mode, sample, now - self._started)
        if frame is None:
            self.stop("Aircraft altitude or track is unavailable")
            return
        error = self._backend.update_aircraft_camera(frame)
        if error:
            self.stop(error)
        elif frame.estimated_attitude:
            self._status = "Estimated aircraft attitude"


def camera_frame(
    mode: AircraftCameraMode,
    sample: MotionSample,
    elapsed: float,
) -> AircraftCameraFrame | None:
    """Translate a normalized navigation pose to a renderer-neutral camera."""
    target = sample.position
    if mode is AircraftCameraMode.OVERHEAD:
        return AircraftCameraFrame(mode, GeoPoint(target.latitude_rad, target.longitude_rad))
    velocity = sample.velocity_m_s
    altitude = target.altitude_m
    if altitude is None or velocity is None:
        return None
    speed = math.hypot(velocity.x, velocity.y)
    if speed <= 0:
        return None
    course = math.atan2(velocity.y, velocity.x)
    estimated = False
    if mode in (AircraftCameraMode.COCKPIT, AircraftCameraMode.FREE_LOOK):
        attitude = sample.orientation or estimate_attitude(speed, -velocity.z, course, 0.0)
        pose = cockpit_pose(target, attitude)
        estimated = (
            sample.orientation is None or sample.orientation_provenance != Provenance.MEASURED
        )
    elif mode is AircraftCameraMode.CHASE:
        pose = chase_pose(target, course)
    else:
        pose = orbit_pose(
            target,
            azimuth_rad=course + math.pi + elapsed * math.tau / 32,
            range_m=math.hypot(430, 315),
            elevation_rad=math.atan2(315, 430),
        )
    roll, pitch, heading = pose.orientation.to_euler()
    point = pose.position
    return AircraftCameraFrame(
        mode,
        GeoPoint(point.latitude_rad, point.longitude_rad, point.altitude_m),
        heading,
        pitch,
        roll,
        estimated,
    )
