# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Compose the isolated camera/perception destination."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from common.resource_cleanup import close_resources
from apps.orcUi.adapters.vision_navigation import VisionNavigationIngress, VisionNavigationUiAdapter
from controllers.computer_vision.navigation_overlay_controller import NavigationOverlayController

from apps.orcUi.frontend.tk.camera_vision_screen import CameraVisionScreen
from apps.orcUi.frontend.tk.orc_ui_app import OrcUiApp
from apps.orcUi.theme_runtime import theme_bundle
from controllers.computer_vision.byte_track_object_tracker import ByteTrackObjectTracker
from controllers.computer_vision.camera_frame_processor import CameraFrameProcessor
from controllers.computer_vision.model_readiness import YoloModelReadiness
from controllers.computer_vision.perception_worker import PerceptionWorker
from controllers.computer_vision.vision_controller import VisionController
from controllers.computer_vision.yolo_object_detector import LazyYoloObjectDetector
from hardware_io.camera.v4l2_camera import V4L2Camera
from hardware_io.camera.v4l2_camera_controls import V4L2CameraProfileController

_LOG = logging.getLogger(__name__)


@dataclass(slots=True)
class VisionComposition:
    """Own the VISION screen and its transient camera/perception runtime."""

    screen: CameraVisionScreen
    controller: VisionController | None
    model_readiness: YoloModelReadiness
    navigation: NavigationOverlayController | None = None
    ingress: VisionNavigationIngress | None = None

    def start(self) -> None:
        """Start navigation ingress without opening the camera or loading AI models."""
        if self.ingress is not None:
            self.ingress.start()

    def prepare(self) -> None:
        """Prepare model assets before the Tk event loop starts."""
        self.start()
        self.model_readiness.prepare()

    def close(self) -> None:
        """Release camera and inference resources if the screen is active."""
        close_resources(*(resource.close for resource in
                          (self.ingress, self.navigation, self.controller) if resource is not None))


def configure_vision(app: OrcUiApp) -> VisionComposition:
    """Create and register the isolated VISION destination."""
    readiness = YoloModelReadiness()
    screen = CameraVisionScreen(
        app,
        theme_bundle=lambda: theme_bundle(app.theme_mode),
    )
    worker = None
    prepare_model = None
    navigation = NavigationOverlayController(app, screen)
    ingress = VisionNavigationIngress(navigation)
    try:
        detector = LazyYoloObjectDetector(readiness, confidence=0.10, image_size=640)
        tracker = ByteTrackObjectTracker(frame_rate=30)
        worker = PerceptionWorker(detector, tracker)
        prepare_model = detector.prepare
    except (RuntimeError, ImportError, OSError) as exc:
        _LOG.info("Vision detection unavailable: %s", exc)
    device = os.environ.get("ORC_CAMERA_DEVICE") or "/dev/video0"
    controller = VisionController(
        app,
        VisionNavigationUiAdapter(screen, navigation),
        V4L2Camera(device, width=1920, height=1080, fps=30.0, pixel_format="MJPG"),
        V4L2CameraProfileController(device),
        CameraFrameProcessor(),
        worker,
        source_label=device,
        prepare_model=prepare_model,
    )
    app.register_screen("VISION", screen, before="CONTROLS")
    return VisionComposition(
        screen=screen,
        controller=controller,
        model_readiness=readiness,
        navigation=navigation,
        ingress=ingress,
    )
