# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Bind the shared lighting screen to the ORC UI shell."""

import os
from collections.abc import Callable
from pathlib import Path

from apps.common.lighting_runtime_factory import create_lighting_controller
from apps.common.uiTheme.lighting import LIGHTING_PANEL_THEME
from apps.orcUi.frontend.tk.orc_ui_app import OrcUiApp
from common.resource_cleanup import ResourceCleanup
from controllers.lighting import LightingPresenter
from frontends.tk.lighting import LightingScreen


def configure_lighting(app: OrcUiApp) -> Callable[[], None]:
    """! @brief Register the Lighting destination and return its resource cleanup.
    @param app Integrated ORC shell receiving the screen or runtime binding.
    @return Its resource cleanup.
    """
    with ResourceCleanup() as startup:
        controller = create_lighting_controller(
            project_root=Path(__file__).resolve().parents[3],
            address=os.getenv("CARUI_LIGHTING_ADDRESS"),
        )
        startup.callback(controller.close)
        presenter = LightingPresenter(controller, None, app.dispatch_ui)
        screen = LightingScreen(
            app,
            theme=LIGHTING_PANEL_THEME,
            back_action=lambda: app.navigate_to("HOME"),
            notification_sink=app.notification_sink,
        )

        def activate() -> None:
            presenter.attach(screen)
            presenter.connect()

        screen.set_activation_callback(activate)
        screen.set_lifecycle_callbacks(detach=presenter.detach, close=presenter.close)
        startup.callback(screen.close)
        app.register_screen("LIGHTING", screen, show_in_navigation=False)

        resources = ResourceCleanup()
        resources.callback(controller.close)
        resources.callback(screen.close)
        startup.release()
        return resources.close
