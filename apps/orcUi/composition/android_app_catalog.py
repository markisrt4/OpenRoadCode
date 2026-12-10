# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Connect the Waydroid catalog picker to the native app launcher."""

from apps.launchers.android_app_launcher import AndroidAppLauncher
from apps.launchers.waydroid_launcher import WaydroidLauncher
from apps.orcUi.frontend.tk.orc_ui_app import OrcUiApp
from apps.orcUi.theme_runtime import theme_bundle
from controllers.poi.android_app_catalog_controller import AndroidAppCatalogController
from frontends.tk.android_app_catalog_dialog import AndroidAppCatalogDialog
from ui.navigation.android_app_view_if import AndroidAppViewRequestHandlerIf


def show_android_app_catalog(app: OrcUiApp, view: AndroidAppViewRequestHandlerIf | None) -> None:
    """Open the app selector in the current navigation screen."""
    if view is None:
        return
    waydroid = WaydroidLauncher()
    launcher = AndroidAppLauncher(
        app_view=view, waydroid=waydroid, navigation_revision=lambda: app.navigation_revision
    )

    def open_listing(package: str) -> None:
        if not app.online_mode.online:
            raise RuntimeError("Switch ORC online to open Google Play.")
        launcher.open_play_listing(package)

    AndroidAppCatalogDialog(
        app.screen_parent,
        AndroidAppCatalogController(
            open_listing,
            app.dispatch_ui,
            installed_packages=lambda: {item.package for item in waydroid.list_apps()},
            open_app=launcher.open_installed_waydroid_app,
        ),
        theme_bundle(app.theme_mode),
    )
