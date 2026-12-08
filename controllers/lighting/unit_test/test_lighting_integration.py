# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Runtime and Tk contract regressions without a display server or Bluetooth."""

from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock, patch

from apps.common import lighting_runtime_factory
from controllers.lighting import DummyLightingController, LightingPresenter
from frontends.tk.lighting.lighting_screen import LightingScreen
from hardware_io.bluetooth.bleak_gatt_transport import BleakUnavailableError
from ui.lighting import LightingConnection, LightingValidity


def test_missing_ble_support_preserves_startup(tmp_path: Path) -> None:
    with (
        patch.object(lighting_runtime_factory, "load_leddmx_config"),
        patch.object(
            lighting_runtime_factory,
            "LedDmxBluetoothController",
            side_effect=BleakUnavailableError("Bleak unavailable"),
        ),
    ):
        backend = lighting_runtime_factory.create_lighting_controller(project_root=tmp_path)
    ui = Mock()
    presenter = LightingPresenter(backend, ui, lambda callback: callback())
    presenter.connect()
    state = presenter.refresh()
    assert state.connection is LightingConnection.UNAVAILABLE
    assert state.validity is LightingValidity.UNAVAILABLE
    assert state.connection_error == "Bleak unavailable"
    presenter.close()
    backend.close()


def test_tk_screen_rebinds_and_discards_late_completions() -> None:
    host = Mock()
    callbacks: list[Callable[[], None]] = []
    backend = DummyLightingController()
    screen = LightingScreen(host, theme={}, back_action=lambda: None)
    presenter = LightingPresenter(backend, None, callbacks.append)

    def activate() -> None:
        presenter.attach(screen)
        presenter.connect()

    screen.set_activation_callback(activate)
    screen.set_lifecycle_callbacks(detach=presenter.detach, close=presenter.close)
    with patch("frontends.tk.lighting.lighting_screen.LightingControlsPanel") as panel_class:
        screen.show()
        panel = panel_class.return_value
        assert panel.set_lighting_request_handler.call_args.args == (presenter,)
        screen.hide()
        assert panel.set_lighting_request_handler.call_args.args == (None,)
        calls = panel.set_lighting_state.call_count
        callbacks.pop(0)()
        assert panel.set_lighting_state.call_count == calls

        screen.show()
        assert panel.set_lighting_state.call_args.args[0].connected
        presenter.request_power(True)
        screen.close()
        calls = panel.set_lighting_state.call_count
        callbacks.pop(0)()
        assert panel.set_lighting_state.call_count == calls
        assert panel.set_lighting_request_handler.call_args.args == (None,)
    backend.close()
