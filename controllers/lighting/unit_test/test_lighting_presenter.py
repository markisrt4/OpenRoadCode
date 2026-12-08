# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Tests for adapting lighting controllers to generic lighting UI contracts."""

import unittest
from collections.abc import Callable
from concurrent.futures import Future

from controllers.lighting import DummyLightingController, LightingPresenter
from ui.lighting import (
    LightingColor,
    LightingOperation,
    LightingRequestHandlerIf,
    LightingState,
    LightingUiIf,
    LightingValidity,
)


class RecordingLightingUi(LightingUiIf):
    def __init__(self) -> None:
        self.states: list[LightingState | None] = []
        self.handler: LightingRequestHandlerIf | None = None

    def set_lighting_state(self, state: LightingState | None) -> None:
        self.states.append(state)

    def set_lighting_request_handler(self, handler: LightingRequestHandlerIf | None) -> None:
        self.handler = handler


class LightingPresenterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.backend = DummyLightingController()
        self.lighting_ui = RecordingLightingUi()
        self.presenter = LightingPresenter(
            self.backend,
            self.lighting_ui,
            dispatch=lambda callback: callback(),
        )

    def test_connect_publishes_connected_state(self) -> None:
        self.presenter.connect()

        self.assertTrue(self.lighting_ui.states[-1].connected)  # type: ignore[union-attr]

    def test_requests_update_backend_and_publish_state(self) -> None:
        self.presenter.connect()
        self.presenter.request_power(True)
        self.presenter.request_brightness(35)
        self.presenter.request_pattern(12)

        state = self.lighting_ui.states[-1]
        self.assertTrue(state.power_enabled)  # type: ignore[union-attr]
        self.assertEqual(state.brightness_percent, 35)  # type: ignore[union-attr]
        self.assertEqual(state.pattern_index, 12)  # type: ignore[union-attr]


class ControlledLightingController(DummyLightingController):
    def __init__(self) -> None:
        super().__init__()
        self.colors: list[Future[None]] = []
        self.reject_power = False

    def set_color(self, color: LightingColor) -> Future[None]:
        future: Future[None] = Future()
        self.colors.append(future)
        return future

    def set_power(self, enabled: bool) -> Future[None]:
        if self.reject_power:
            raise ValueError("Rejected power")
        return super().set_power(enabled)

    def accept_color(self, color: LightingColor) -> None:
        super().set_color(color).result()


def test_pending_completion_order_and_error_recovery() -> None:
    backend = ControlledLightingController()
    backend.connect().result()
    backend.set_power(True).result()
    backend.set_brightness(42).result()
    ui = RecordingLightingUi()
    callbacks: list[Callable[[], None]] = []
    presenter = LightingPresenter(backend, ui, callbacks.append)
    assert presenter.refresh().validity is LightingValidity.COMMANDED

    first = LightingColor(255, 0, 0)
    second = LightingColor(0, 0, 255)
    presenter.request_color(first)
    presenter.request_color(second)
    assert presenter.refresh().pending_operations == (LightingOperation.COLOR,) * 2

    backend.accept_color(second)
    backend.colors[1].set_result(None)
    assert presenter.refresh().pending_operations == (LightingOperation.COLOR,) * 2
    callbacks.pop(0)()
    assert presenter.refresh().pending_operations == (LightingOperation.COLOR,)

    backend.colors[0].set_exception(OSError("Old request"))
    callbacks.pop(0)()
    final = presenter.refresh()
    assert final.error_message is None
    assert final.color == second
    assert not final.pending_operations

    presenter.request_color(first)
    backend.colors[-1].set_exception(OSError("No device"))
    callbacks.pop(0)()
    failed = presenter.refresh()
    assert failed.error_message == "Lighting error: No device"
    assert failed.connected and failed.power_enabled
    assert failed.color == second and failed.brightness_percent == 42

    presenter.request_color(first)
    backend.accept_color(first)
    backend.colors[-1].set_result(None)
    callbacks.pop(0)()
    assert presenter.refresh().color == first
    assert presenter.refresh().error_message is None


def test_older_success_cannot_clear_newer_failure() -> None:
    backend = ControlledLightingController()
    ui = RecordingLightingUi()
    callbacks: list[Callable[[], None]] = []
    presenter = LightingPresenter(backend, ui, callbacks.append)
    presenter.request_color(LightingColor(1, 2, 3))
    backend.reject_power = True
    presenter.request_power(True)
    backend.colors[0].set_result(None)
    callbacks.pop(0)()
    state = presenter.refresh()
    assert state.error_message == "Lighting error: Rejected power"
    assert state.power_enabled is None


def test_invalid_and_unsupported_requests_do_not_invoke_commands() -> None:
    backend = ControlledLightingController()
    presenter = LightingPresenter(backend, RecordingLightingUi(), lambda callback: callback())
    presenter.request_brightness(True)
    assert presenter.refresh().error_message is not None
    presenter.request_music_mode(5)
    assert backend.current_state().music_mode is None
    presenter.request_pattern(-1)
    assert backend.current_state().pattern_index is None


def test_detach_and_close_block_publication_from_queued_completions() -> None:
    ui = RecordingLightingUi()
    backend = ControlledLightingController()
    callbacks: list[Callable[[], None]] = []
    presenter = LightingPresenter(backend, ui, callbacks.append)
    presenter.request_color(LightingColor(1, 2, 3))
    presenter.detach()
    length = len(ui.states)
    backend.colors[-1].cancel()
    callbacks.pop(0)()
    assert len(ui.states) == length
    assert ui.handler is None

    presenter.attach(ui)
    assert presenter.refresh().pending_operations == ()
    presenter.request_color(LightingColor(4, 5, 6))
    presenter.close()
    length = len(ui.states)
    backend.colors[-1].set_result(None)
    callbacks.pop(0)()
    assert len(ui.states) == length
    assert ui.handler is None
