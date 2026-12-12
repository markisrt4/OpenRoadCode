# SPDX-License-Identifier: MIT

from collections.abc import Callable
from unittest.mock import Mock

from controllers.navigation.offroad_command_controller import OffroadCommandController
from ui.navigation.navigation_request_handler_if import NavigationRequestHandlerIf
from ui.system import StatusMessage, StatusSeverity
from ui.ui_dispatcher_if import UiDispatcherIf


def _setup() -> tuple[
    OffroadCommandController,
    Mock,
    list[Callable[[], None]],
    list[Callable[[], None]],
    list[StatusMessage],
]:
    commands = Mock(spec=NavigationRequestHandlerIf)
    dispatcher = Mock(spec=UiDispatcherIf)
    work: list[Callable[[], None]] = []
    ui: list[Callable[[], None]] = []
    statuses: list[StatusMessage] = []
    dispatcher.dispatch_ui.side_effect = ui.append
    handler = OffroadCommandController(commands, dispatcher, work.append, statuses.append)
    return handler, commands, work, ui, statuses


def test_calibrate_and_zero_heading_report_completion_on_ui_thread() -> None:
    handler, commands, work, ui, statuses = _setup()

    handler.request_stationary_calibration()
    handler.request_heading_reset()
    assert len(work) == 1
    assert statuses[-1].summary == "Calibrating · keep vehicle still"
    commands.request_stationary_calibration.assert_not_called()

    work.pop()()
    commands.request_stationary_calibration.assert_called_once_with()
    assert statuses[-1].severity == StatusSeverity.INFORMATION
    ui.pop()()
    assert statuses[-1].summary == "Stationary calibration complete"
    assert statuses[-1].severity == StatusSeverity.SUCCESS

    handler.request_heading_reset()
    work.pop()()
    ui.pop()()
    commands.request_heading_reset.assert_called_once_with()
    assert statuses[-1].summary == "Relative heading zeroed"


def test_command_error_recovers_and_shutdown_drops_completion() -> None:
    handler, commands, work, ui, statuses = _setup()
    commands.request_stationary_calibration.side_effect = RuntimeError("service unavailable")
    handler.request_stationary_calibration()
    work.pop()()
    ui.pop()()
    assert statuses[-1].summary == "Calibration failed"
    assert statuses[-1].severity == StatusSeverity.ERROR
    assert statuses[-1].detail == "service unavailable"

    handler.request_heading_reset()
    work.pop()()
    handler.close()
    ui.pop()()
    assert statuses[-1].summary == "Resetting relative heading"
    handler.request_heading_reset()
    assert work == []
