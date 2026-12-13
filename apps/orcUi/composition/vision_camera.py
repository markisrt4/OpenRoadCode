# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Select camera hardware at composition, keeping platform access out of widgets."""

import os
from collections.abc import Mapping

from avforge_vision.native_camera import NativeCamera

from hardware_io.camera.android_bridge_camera import AndroidBridgeCamera
from hardware_io.camera.camera_controls_if import CameraControlsIf
from hardware_io.camera.camera_if import CameraIf
from hardware_io.camera.latest_frame_camera import LatestFrameCamera
from hardware_io.camera.software_camera_controls import SoftwareCameraControls
from hardware_io.camera.v4l2_camera import V4L2Camera
from hardware_io.camera.v4l2_camera_controls import V4L2CameraProfileController


def create_vision_camera(
    environment: Mapping[str, str] | None = None,
) -> tuple[CameraIf, CameraControlsIf, str]:
    """! @brief Use Android streaming on Termux and V4L2 on desktop/Linux by default.
    @param environment Process environment mapping used for runtime feature policy.
    @return Frame source, camera controls, and display identity for the selected backend.
    @exception ValueError The configured camera backend is neither Android Bridge nor V4L2.
    """
    environment = os.environ if environment is None else environment
    termux = environment.get("PREFIX", "").startswith("/data/data/com.termux/files/usr")
    source = environment.get(
        "OPENROADCODE_VISION_CAMERA_SOURCE", "android_bridge" if termux else "v4l2"
    )
    if source == "android_bridge":
        base_url = environment.get("OPENROADCODE_VISION_BRIDGE_URL", "http://127.0.0.1:8767")
        return (
            LatestFrameCamera(AndroidBridgeCamera(base_url)),
            SoftwareCameraControls(),
            "Android Bridge camera",
        )
    if source in ("v4l2", "native_v4l2"):
        device = environment.get("OPENROADCODE_VISION_CAMERA_DEVICE") or environment.get(
            "ORC_CAMERA_DEVICE"
        )
        return (
            NativeCamera(device, width=1920, height=1080, fps=30)
            if source == "native_v4l2"
            else V4L2Camera(device, width=1920, height=1080, fps=30.0, pixel_format="MJPG"),
            V4L2CameraProfileController(device) if device else SoftwareCameraControls(),
            device or "Automatic Linux camera",
        )
    raise ValueError(
        "OPENROADCODE_VISION_CAMERA_SOURCE must be android_bridge or v4l2 or native_v4l2"
    )
