# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Bind libAVForge to ORC diagnostics."""

from avforge_vision.v4l2_camera import V4L2Camera as Backend

from common.logging.diagnostics import ComponentLog
from hardware_io.camera.v4l2_discovery import capture_devices


class V4L2Camera(Backend):
    """Preserve the ORC logging boundary for the shared implementation."""

    log_factory = ComponentLog

    @staticmethod
    def discover() -> list[str]:
        """Refresh camera candidates on each open."""
        return capture_devices()
