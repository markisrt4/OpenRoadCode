# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Bind libAVForge to ORC diagnostics."""

from avforge_vision.byte_track_object_tracker import ByteTrackObjectTracker as Backend

from common.logging.diagnostics import ComponentLog


class ByteTrackObjectTracker(Backend):
    """Preserve the ORC logging boundary for the shared implementation."""

    log_factory = ComponentLog
