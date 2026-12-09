# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief The ORC UI Lighting destination opens the shared controls."""

from unittest.mock import Mock, patch

from apps.orcUi.composition.lighting import configure_lighting
from apps.orcUi.frontend.tk.orc_ui_app import OrcUiApp
from controllers.lighting import DummyLightingController
from ui.lighting import LightingConnection


def test_lighting_destination_shows_controls_and_releases_controller() -> None:
    """! @brief Verify that lighting destination shows controls and releases controller."""
    app = OrcUiApp.__new__(OrcUiApp)
    app._screen_registry = {}
    app._shell = Mock()
    app._root = Mock()
    app._content = Mock()
    app._active_screen = None
    app.notification_sink = Mock()
    controller = DummyLightingController()
    with (
        patch(
            "apps.orcUi.composition.lighting.create_lighting_controller",
            return_value=controller,
        ) as factory,
        patch("frontends.tk.lighting.lighting_screen.LightingControlsPanel") as panel_class,
        patch.object(app, "clear_screen_content"),
        patch.object(app, "dispatch_ui", side_effect=lambda callback: callback()),
        patch.object(app, "_show_placeholder") as placeholder,
    ):
        close = configure_lighting(app)
        try:
            factory.assert_called_once()
            app.navigate_to("LIGHTING")

            placeholder.assert_not_called()
            panel = panel_class.return_value
            panel.pack.assert_called_once_with(fill="both", expand=True)
            state = panel.set_lighting_state.call_args.args[0]
            assert state.connection is LightingConnection.CONNECTED
            assert state.capabilities.rgb
            app.notification_sink.publish.assert_not_called()
        finally:
            close()

        assert panel.set_lighting_request_handler.call_args.args == (None,)
        assert not controller.is_connected
