# SPDX-License-Identifier: MIT

"""Dispatch off-road navigation commands and report their outcome."""

from collections.abc import Callable

from ui.navigation.navigation_request_handler_if import (
    NavigationCommandState,
    NavigationRequestHandlerIf,
)
from ui.system import StatusMessage, StatusSeverity
from ui.ui_dispatcher_if import UiDispatcherIf


class OffroadCommandController(NavigationRequestHandlerIf):
    """Run one navigation command at a time and return status on the UI thread."""

    def __init__(
        self,
        commands: NavigationRequestHandlerIf,
        dispatcher: UiDispatcherIf,
        run_work: Callable[[Callable[[], None]], None],
        show_state: Callable[[NavigationCommandState], None],
        on_calibration_result: Callable[[StatusMessage], None],
    ) -> None:
        self._commands = commands
        self._dispatcher = dispatcher
        self._run_work = run_work
        self._show_state = show_state
        self._on_calibration_result = on_calibration_result
        self._pending = False
        self._closed = False

    def request_stationary_calibration(self) -> None:
        """Request stationary calibration on the command worker."""
        self._submit(
            self._commands.request_stationary_calibration,
            "Calibrating · keep vehicle still",
            "Stationary calibration complete",
            "Calibration failed",
            on_complete=self._on_calibration_result,
        )

    def request_heading_reset(self) -> None:
        """Request relative heading reset on the command worker."""
        self._submit(
            self._commands.request_heading_reset,
            "Resetting relative heading",
            "Relative heading zeroed",
            "Heading reset failed",
        )

    def close(self) -> None:
        """Discard any completion dispatched after shutdown."""
        self._closed = True

    def _submit(
        self,
        command: Callable[[], None],
        pending: str,
        success: str,
        failure: str,
        *,
        on_complete: Callable[[StatusMessage], None] | None = None,
    ) -> None:
        if self._closed or self._pending:
            return
        self._pending = True
        self._show_state(NavigationCommandState(pending=True, status=StatusMessage(pending)))

        def work() -> None:
            try:
                command()
            except Exception as error:
                status = StatusMessage(failure, StatusSeverity.ERROR, str(error), "navigation")
            else:
                status = StatusMessage(success, StatusSeverity.SUCCESS, source="navigation")
            self._dispatcher.dispatch_ui(lambda: self._complete(status, on_complete))

        try:
            self._run_work(work)
        except RuntimeError as error:
            self._complete(
                StatusMessage(failure, StatusSeverity.ERROR, str(error), "navigation"),
                on_complete,
            )

    def _complete(
        self, status: StatusMessage, on_complete: Callable[[StatusMessage], None] | None
    ) -> None:
        self._pending = False
        if not self._closed:
            self._show_state(NavigationCommandState(pending=False, status=status))
            if on_complete is not None:
                on_complete(status)
