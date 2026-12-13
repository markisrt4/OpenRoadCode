# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Platform defaults and explicit camera selection are composition decisions."""

from unittest.mock import Mock, patch

import pytest

from apps.orcUi.composition.vision_camera import create_vision_camera
from hardware_io.camera.latest_frame_camera import LatestFrameCamera
from hardware_io.camera.software_camera_controls import SoftwareCameraControls
from hardware_io.camera.v4l2_camera import V4L2Camera


def test_termux_defaults_to_the_bridge_without_opening_it():
    """! @brief Verify that Termux defaults to the bridge without opening it."""
    camera, controls, label = create_vision_camera({"PREFIX": "/data/data/com.termux/files/usr"})
    assert isinstance(camera, LatestFrameCamera)
    assert isinstance(controls, SoftwareCameraControls)
    assert not camera.is_open and label == "Android Bridge camera"


def test_desktop_keeps_v4l2_and_explicit_device_selection():
    """! @brief Verify that desktop keeps v4l2 and explicit device selection."""
    camera, _, label = create_vision_camera({"OPENROADCODE_VISION_CAMERA_DEVICE": "/dev/video2"})
    assert isinstance(camera, V4L2Camera)
    assert camera.device == label == "/dev/video2"


def test_explicit_bridge_can_be_used_from_a_remote_linux_runtime():
    """! @brief Verify that explicit bridge can be used from a remote Linux runtime."""
    with patch("apps.orcUi.composition.vision_camera.AndroidBridgeCamera") as factory:
        create_vision_camera(
            {
                "OPENROADCODE_VISION_CAMERA_SOURCE": "android_bridge",
                "OPENROADCODE_VISION_BRIDGE_URL": "http://phone:8767",
            }
        )
        factory.assert_called_once_with("http://phone:8767")


def test_bad_source_is_rejected_before_any_device_is_opened():
    """! @brief Verify that bad source is rejected before any device is opened."""
    with pytest.raises(ValueError, match="android_bridge or v4l2"):
        create_vision_camera({"OPENROADCODE_VISION_CAMERA_SOURCE": "unknown"})


def test_termux_composition_wires_bridge_frames_into_existing_vision_controller():
    """! @brief Verify that Termux composition wires bridge frames into existing vision controller."""
    from apps.orcUi.composition.vision import configure_vision

    with (
        patch.dict("os.environ", {"PREFIX": "/data/data/com.termux/files/usr"}, clear=True),
        patch("apps.orcUi.composition.vision.CameraVisionScreen"),
        patch("apps.orcUi.composition.vision.YoloModelReadiness"),
        patch("apps.orcUi.composition.vision.LazyYoloObjectDetector"),
        patch("apps.orcUi.composition.vision.ByteTrackObjectTracker"),
        patch("apps.orcUi.composition.vision.VisionController") as controller,
    ):
        composition = configure_vision(Mock())
        camera, controls = controller.call_args.args[2:4]
        assert isinstance(camera, LatestFrameCamera)
        assert isinstance(controls, SoftwareCameraControls)
        assert controller.call_args.kwargs["source_label"] == "Android Bridge camera"
        assert not camera.is_open
        composition.close()


def test_desktop_auto_selection_uses_generic_software_controls():
    """! @brief Verify that desktop auto selection uses generic software controls."""
    camera, controls, label = create_vision_camera({})
    assert isinstance(camera, V4L2Camera)
    assert isinstance(controls, SoftwareCameraControls)
    assert camera.device == "auto"
    assert label == "Automatic Linux camera"
    assert not camera.is_open


def test_legacy_camera_device_override_is_preserved():
    """! @brief Verify that legacy camera device override is preserved."""
    camera, _, label = create_vision_camera({"ORC_CAMERA_DEVICE": "/dev/video4"})
    assert camera.device == label == "/dev/video4"


def test_native_v4l2_uses_the_selected_device_and_shares_pixels():
    """! @brief Preserve capture metadata and buffer ownership across the native boundary."""
    import sys
    from types import SimpleNamespace

    import numpy as np

    source = Mock()
    image = np.zeros((2, 2, 3), dtype=np.uint8)
    source.read.return_value = SimpleNamespace(image=image, sequence=8, timestamp_s=3.25)
    factory = Mock(return_value=source)
    with patch.dict(sys.modules, avforge=SimpleNamespace(V4L2Camera=factory)):
        camera, _, _ = create_vision_camera(
            {
                "OPENROADCODE_VISION_CAMERA_SOURCE": "native_v4l2",
                "OPENROADCODE_VISION_CAMERA_DEVICE": "/dev/video3",
            }
        )
        with camera:
            frame = camera.read()
        factory.assert_called_once_with("/dev/video3", 1920, 1080, 30)
        source.close.assert_called_once()
        assert frame.image is image
        assert (frame.timestamp_s, frame.sequence) == (3.25, 8)
