# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from collections.abc import Callable
from unittest.mock import Mock

import pytest

from controllers.navigation.host_location_permission_if import HostLocationServiceUnavailable
from controllers.navigation.host_location_settings_controller import HostLocationSettingsController


def setup_controller(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[
    HostLocationSettingsController, Mock, Mock, list[Callable[[], None]], list[Callable[[], None]]
]:
    jobs: list[Callable[[], None]] = []
    callbacks: list[Callable[[], None]] = []
    monkeypatch.setattr(
        "controllers.navigation.host_location_settings_controller.threading.Thread",
        lambda **kwargs: Mock(start=lambda: jobs.append(kwargs["target"])),
    )
    dispatcher, ui, permission = Mock(), Mock(), Mock()
    dispatcher.dispatch_ui.side_effect = lambda callback: callbacks.append(callback)
    controller = HostLocationSettingsController(dispatcher, ui, permission)
    controller.show()
    return controller, ui, permission, jobs, callbacks


def test_share_request_opens_permission_page_once_and_never_claims_consent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller, ui, permission, jobs, callbacks = setup_controller(monkeypatch)
    controller.share_host_location()
    controller.share_host_location()
    assert len(jobs) == 1
    assert ui.set_host_location_state.call_args.args[0].busy
    jobs.pop()()
    permission.open_permission_page.assert_called_once()
    callbacks.pop()()
    state = ui.set_host_location_state.call_args.args[0]
    assert not state.busy
    assert "Share host location" in state.status


def test_service_failure_is_visible_and_allows_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    controller, ui, permission, jobs, callbacks = setup_controller(monkeypatch)
    permission.open_permission_page.side_effect = RuntimeError("Location service unavailable")
    controller.share_host_location()
    jobs.pop()()
    callbacks.pop()()
    assert ui.set_host_location_state.call_args.args[0].status == "Location service unavailable"
    controller.share_host_location()
    assert len(jobs) == 1


def test_unavailable_service_offers_restart_then_opens_permission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller, ui, permission, jobs, callbacks = setup_controller(monkeypatch)
    permission.open_permission_page.side_effect = [HostLocationServiceUnavailable(), None]

    controller.share_host_location()
    jobs.pop()()
    callbacks.pop()()
    state = ui.set_host_location_state.call_args.args[0]
    assert state.can_restart
    assert "not running" in state.status

    controller.restart_location_service()
    jobs.pop()()
    permission.restart_location_service.assert_called_once()
    assert permission.open_permission_page.call_count == 2
    callbacks.pop()()
    state = ui.set_host_location_state.call_args.args[0]
    assert not state.can_restart
    assert "Permission page opened" in state.status


@pytest.mark.parametrize("lifecycle", ["hide", "close"])
def test_late_worker_and_ui_callbacks_cannot_update_a_hidden_or_closed_screen(
    monkeypatch: pytest.MonkeyPatch, lifecycle: str
) -> None:
    controller, ui, permission, jobs, callbacks = setup_controller(monkeypatch)
    controller.share_host_location()
    jobs.pop()()
    getattr(controller, lifecycle)()
    ui.reset_mock()
    callbacks.pop()()
    ui.set_host_location_state.assert_not_called()
    assert permission.open_permission_page.call_args.args[0]()
    controller.share_host_location()
    assert not jobs


def test_hide_before_service_check_cancels_the_native_launch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller, ui, permission, jobs, callbacks = setup_controller(monkeypatch)
    permission.open_permission_page.side_effect = lambda cancelled: (
        None if cancelled() else pytest.fail("not cancelled")
    )
    controller.share_host_location()
    controller.hide()
    jobs.pop()()
    assert not callbacks
    controller.show()
    assert not ui.set_host_location_state.call_args.args[0].busy


def test_unavailable_platform_never_starts_permission_work() -> None:
    ui, permission = Mock(), Mock()
    controller = HostLocationSettingsController(Mock(), ui, permission, available=False)
    controller.show()
    assert not ui.set_host_location_state.call_args.args[0].can_share
    assert "Android sensor bridge" in ui.set_host_location_state.call_args.args[0].status
    controller.share_host_location()
    permission.open_permission_page.assert_not_called()


def test_source_status_keeps_permission_message_and_is_safe_after_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller, ui, _, _, callbacks = setup_controller(monkeypatch)
    controller.update_location_status("Live location · Browser", "Android sharing paused.")
    callbacks.pop()()
    state = ui.set_host_location_state.call_args.args[0]
    assert state.location_status == "Live location · Browser"
    assert "Share this computer" in state.status
    controller.update_location_status("Location expired", "Android waiting")
    controller.close()
    ui.reset_mock()
    callbacks.pop()()
    ui.set_host_location_state.assert_not_called()


def test_restart_preserves_live_and_android_delivery_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller, ui, permission, jobs, callbacks = setup_controller(monkeypatch)
    controller.update_location_status("Live GPS fix", "Android delivery ready")
    callbacks.pop()()
    permission.open_permission_page.side_effect = [HostLocationServiceUnavailable(), None]
    controller.share_host_location()
    jobs.pop()()
    callbacks.pop()()
    controller.restart_location_service()
    jobs.pop()()
    callbacks.pop()()
    state = ui.set_host_location_state.call_args.args[0]
    assert state.location_status == "Live GPS fix"
    assert state.android_status == "Android delivery ready"
    assert not state.busy and not state.can_restart
