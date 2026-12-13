# SPDX-License-Identifier: MIT

from collections.abc import Callable
from unittest.mock import Mock

from controllers.navigation.offroad_command_controller import OffroadCommandController
from ui.navigation.navigation_request_handler_if import (
    NavigationCommandState,
    NavigationRequestHandlerIf,
)
from ui.system import StatusMessage, StatusSeverity
from ui.ui_dispatcher_if import UiDispatcherIf


def _setup(
    results: list[StatusMessage],
) -> tuple[
    OffroadCommandController,
    Mock,
    list[Callable[[], None]],
    list[Callable[[], None]],
    list[NavigationCommandState],
]:
    commands = Mock(spec=NavigationRequestHandlerIf)
    dispatcher = Mock(spec=UiDispatcherIf)
    work: list[Callable[[], None]] = []
    ui: list[Callable[[], None]] = []
    states: list[NavigationCommandState] = []
    dispatcher.dispatch_ui.side_effect = ui.append
    handler = OffroadCommandController(
        commands, dispatcher, work.append, states.append, results.append
    )
    return handler, commands, work, ui, states


def test_calibrate_and_zero_heading_report_completion_on_ui_thread() -> None:
    results: list[StatusMessage] = []
    handler, commands, work, ui, states = _setup(results)

    handler.request_stationary_calibration()
    handler.request_heading_reset()
    assert len(work) == 1
    assert states[-1].pending
    assert states[-1].status.summary == "Calibrating · keep vehicle still"
    assert results == []
    commands.request_stationary_calibration.assert_not_called()

    work.pop()()
    commands.request_stationary_calibration.assert_called_once_with()
    assert states[-1].status.severity == StatusSeverity.INFORMATION
    ui.pop()()
    assert not states[-1].pending
    assert states[-1].status.summary == "Stationary calibration complete"
    assert states[-1].status.severity == StatusSeverity.SUCCESS
    assert results == [states[-1].status]

    handler.request_heading_reset()
    work.pop()()
    ui.pop()()
    commands.request_heading_reset.assert_called_once_with()
    assert not states[-1].pending
    assert states[-1].status.summary == "Relative heading zeroed"
    assert len(results) == 1


def test_command_error_recovers_and_shutdown_drops_completion() -> None:
    results: list[StatusMessage] = []
    handler, commands, work, ui, states = _setup(results)
    commands.request_stationary_calibration.side_effect = RuntimeError("service unavailable")
    handler.request_stationary_calibration()
    work.pop()()
    ui.pop()()
    assert not states[-1].pending
    assert states[-1].status.summary == "Calibration failed"
    assert states[-1].status.severity == StatusSeverity.ERROR
    assert states[-1].status.detail == "service unavailable"
    assert results == [states[-1].status]

    commands.request_stationary_calibration.side_effect = None
    handler.request_stationary_calibration()
    work.pop()()
    handler.close()
    ui.pop()()
    assert states[-1].pending
    assert states[-1].status.summary == "Calibrating · keep vehicle still"
    assert len(results) == 1
    handler.request_heading_reset()
    assert work == []
