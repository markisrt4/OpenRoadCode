# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Bind libAVForge to ORC diagnostics."""

from avforge_vision.yolo_object_detector import DEFAULT_ROAD_CLASSES as DEFAULT_ROAD_CLASSES
from avforge_vision.yolo_object_detector import LazyYoloObjectDetector as LazyYoloObjectDetector
from avforge_vision.yolo_object_detector import YoloObjectDetector as Backend

from common.logging.diagnostics import ComponentLog


class YoloObjectDetector(Backend):
    """Preserve the ORC logging boundary for the shared implementation."""

    log_factory = ComponentLog
