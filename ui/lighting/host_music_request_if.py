# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Semantic host-music controls used by the web lighting frontend."""

from typing import Protocol, TypedDict


class HostMusicState(TypedDict):
    """Availability and ownership of an application's host-music output."""

    available: bool
    enabled: bool
    connected: bool


class HostMusicRequestIf(Protocol):
    """Read and set host music lighting ownership through a request interface."""

    def state(self) -> HostMusicState:
        """Return current host music availability and ownership.

        @return Current host music status.
        """
        ...

    def set_enabled(self, enabled: bool) -> HostMusicState:
        """Grant or relinquish output control for the host audio analyzer.

        @param enabled True to grant analyzer ownership.
        @return Current host music status after handling the request.
        """
        ...
