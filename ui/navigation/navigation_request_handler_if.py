# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Requests emitted by navigation and orientation controls."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ui.system.status_ui_if import StatusMessage


@dataclass(frozen=True, slots=True)
class NavigationCommandState:
    """! @brief Progress and result for navigation controls.

    @param pending Whether a command is running and the controls should be disabled.
    @param status Human-readable progress or result.
    """

    pending: bool
    status: StatusMessage


class NavigationRequestHandlerIf(ABC):
    """Handle user requests that affect navigation estimation."""

    @abstractmethod
    def request_stationary_calibration(self) -> None:
        """Request calibration while the vehicle is stationary."""
        ...

    @abstractmethod
    def request_heading_reset(self) -> None:
        """Request that the relative heading be reset to zero."""
        ...
