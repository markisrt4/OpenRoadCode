# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Navigation command-service components."""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .navigation_command_service import (
        CALCULATE_ROUTE_COMMAND,
        CALIBRATE_STATIONARY_COMMAND,
        RESET_HEADING_COMMAND,
        NavigationCommandResult,
        NavigationCommandService,
    )

__all__ = [
    "CALCULATE_ROUTE_COMMAND",
    "CALIBRATE_STATIONARY_COMMAND",
    "RESET_HEADING_COMMAND",
    "NavigationCommandResult",
    "NavigationCommandService",
]


def __getattr__(name: str) -> object:
    """Load the command service only when a client requests one of its exports."""
    if name not in __all__:
        raise AttributeError(name)
    service = import_module(".navigation_command_service", __name__)
    return getattr(service, name)
