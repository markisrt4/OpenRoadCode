# SPDX-License-Identifier: MIT
"""Exercise the update checks and consent boundary without network access."""

import pathlib
from concurrent.futures import Future
from subprocess import CompletedProcess
from unittest.mock import Mock

import pytest

from controllers.system.software_update import (
    AvailableUpdate,
    CheckoutUpdates,
    SoftwareUpdateController,
)


def test_non_master_skips_fetch(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checkout = CheckoutUpdates(tmp_path)
    git = Mock(return_value=CompletedProcess([], 0, stdout="fix/rpi5-cleanup\n"))
    monkeypatch.setattr(checkout, "_git", git)
    assert checkout.check() is None
    git.assert_called_once_with("symbolic-ref", "--quiet", "--short", "HEAD", check=False)


def test_changed_checkout_refuses_approved_update(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout = CheckoutUpdates(tmp_path)
    monkeypatch.setattr(checkout, "_clean_master_head", Mock(return_value="different-head"))
    git = Mock()
    monkeypatch.setattr(checkout, "_git", git)
    with pytest.raises(RuntimeError, match="checkout changed"):
        checkout.apply(AvailableUpdate("old", "new"))
    git.assert_not_called()


def test_restart_runs_only_after_successful_approved_update() -> None:
    dispatcher = Mock()
    checkout, offer, restart = Mock(), Mock(), Mock()
    controller = SoftwareUpdateController(
        checkout, dispatcher, online=lambda: True, offer=offer, report_error=Mock(), restart=restart
    )
    result: Future[AvailableUpdate | None] = Future()
    update = AvailableUpdate("old", "123456789abcdef")
    result.set_result(update)

    try:
        controller._show_result(result)
        checkout.apply.assert_not_called()
        restart.assert_not_called()

        revision, accept = offer.call_args.args
        assert revision == "12345678"
        accept()
    finally:
        controller._executor.shutdown(wait=True)
    checkout.apply.assert_called_once_with(update)
    restart.assert_not_called()
    dispatcher.dispatch_ui.call_args.args[0]()
    restart.assert_called_once_with()
    controller.close()
