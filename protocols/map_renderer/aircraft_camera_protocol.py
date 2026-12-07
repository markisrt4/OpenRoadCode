# SPDX-License-Identifier: MIT
"""Native aircraft camera capability and applied-frame acknowledgement."""

from dataclasses import dataclass

AIRCRAFT_CAMERA_EVENT_TOPIC = "map.camera.aircraft"


@dataclass(frozen=True, slots=True)
class NativeAircraftCameraReport:
    generation: int
    applied: int


def decode_aircraft_camera_report(payload: object) -> NativeAircraftCameraReport | None:
    if not isinstance(payload, dict) or payload.get("version") != 1:
        return None
    generation, applied = payload.get("generation"), payload.get("applied")
    if type(generation) is not int or type(applied) is not int or min(generation, applied) < 0:
        return None
    return NativeAircraftCameraReport(generation, applied)
