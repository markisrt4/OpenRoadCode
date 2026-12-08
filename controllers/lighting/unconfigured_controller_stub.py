# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from concurrent.futures import Future

from common.logging.diagnostics import ComponentLog
from controllers.lighting.lighting_controller_stub import (
    LightingControllerStub,
)
from controllers.lighting.lighting_types import LightingState
from ui.lighting.lighting_values import LightingConnection


class UnconfiguredControllerStub(LightingControllerStub):
    """Notify consumers that lighting support is not configured."""

    def __init__(self, reason: str) -> None:
        super().__init__(
            LightingState(connection=LightingConnection.UNAVAILABLE, connection_error=reason)
        )
        self._diagnostics = ComponentLog("lighting.backend", "lighting")
        self._diagnostics.changed("availability", "unconfigured")
        self._reason = reason

    def _result(self) -> Future[None]:
        future: Future[None] = Future()
        future.set_exception(RuntimeError(self._reason))
        return future
