# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Deterministic navigation simulation for development without hardware."""

from datetime import datetime, timezone

from navigationforge.navigation_state import NavigationState
from navigationforge.simulated_navigation import advance_demo_state, initial_demo_state

from controllers.navigation.navigation_controller_stub import NavigationControllerStub


class SimulatedNavigationController(NavigationControllerStub):
    """Expose shared navigation samples through the application controller lifecycle."""

    def __init__(self, step_radians: float = 0.08) -> None:
        super().__init__(initial_demo_state(datetime.now(timezone.utc)))
        self._step_rad = step_radians
        self._phase_rad = 0.0

    def read_state(self) -> NavigationState:
        current = super().read_state()
        self._phase_rad += self._step_rad
        state = advance_demo_state(current, self._phase_rad, datetime.now(timezone.utc))
        self.set_state(state)
        return state
