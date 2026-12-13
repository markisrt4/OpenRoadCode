# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Bind libAVForge to ORC diagnostics."""

from avforge_vision.perception_worker import PerceptionWorker as Backend

from common.logging.diagnostics import ComponentLog
from common.logging.structured import operation


class PerceptionWorker(Backend):
    """Preserve the ORC logging boundary for the shared implementation."""

    log_factory = ComponentLog
    operation = staticmethod(operation)
