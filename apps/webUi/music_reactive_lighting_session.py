# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Web-facing control surface for music-reactive lighting."""

from __future__ import annotations

from collections.abc import Callable

from controllers.lighting import MusicReactiveLighting
from ui.lighting.host_music_request_if import HostMusicRequestIf, HostMusicState


class WebMusicReactiveLightingSession(HostMusicRequestIf):
    """Expose music-reactive lighting state without leaking backend details."""

    def __init__(
        self,
        reactive_lighting: MusicReactiveLighting | None = None,
        *,
        close_controller: Callable[[], None] | None = None,
    ) -> None:
        self._reactive_lighting = reactive_lighting
        self._close_controller = close_controller

    def close(self) -> None:
        """Release the optional controller owned by this web session."""
        self._reactive_lighting = None
        close_controller = self._close_controller
        self._close_controller = None
        if close_controller is not None:
            close_controller()

    def state(self) -> HostMusicState:
        """Return availability, enable state, and hardware connection state."""
        reactive = self._reactive_lighting
        if reactive is None:
            return {
                "available": False,
                "enabled": False,
                "connected": False,
            }
        return {
            "available": True,
            "enabled": reactive.is_enabled,
            "connected": reactive.is_connected,
        }

    def set_enabled(self, enabled: bool) -> HostMusicState:
        """Enable or disable music-reactive lighting and return current state."""
        reactive = self._reactive_lighting
        if reactive is None:
            raise RuntimeError("Music-reactive lighting is unavailable")
        reactive.set_enabled(enabled)
        return self.state()
