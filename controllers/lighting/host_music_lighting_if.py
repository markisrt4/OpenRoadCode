# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Controller contract for host-driven lighting output."""

from concurrent.futures import Future
from typing import Protocol

from controllers.lighting.lighting_types import RgbColor


class HostMusicLightingIf(Protocol):
    """Controller operations used by the host music output bridge."""

    @property
    def is_connected(self) -> bool:
        """Report whether output can reach the configured device.

        @return True when connected.
        """
        ...

    @property
    def host_music_enabled(self) -> bool:
        """Report whether the analyzer currently owns lighting output.

        @return True when analyzer output is enabled.
        """
        ...

    def set_host_music_enabled(self, enabled: bool) -> None:
        """Set ownership of host-driven lighting.

        @param enabled True to grant the analyzer control.
        """
        ...

    def apply_host_music(self, color: RgbColor, brightness: int) -> Future[None] | None:
        """Apply one analyzer frame while the analyzer owns output.

        @param color Frame color.
        @param brightness Frame brightness in percent.
        @return Completion future, or None if output was skipped.
        """
        ...
