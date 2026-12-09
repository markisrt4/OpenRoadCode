# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Translate an explicit app choice into a Play Store handoff."""

from collections.abc import Callable
from threading import Thread

from controllers.poi.business_provider_catalog import android_install_choices, get_business_provider
from ui.navigation.android_app_catalog_if import AndroidAppChoice, AndroidAppGroup


class AndroidAppCatalogController:
    """Dispatch a single selected listing away from the presentation thread."""

    def __init__(
        self,
        open_listing: Callable[[str], None],
        dispatch_ui: Callable[[Callable[[], None]], None],
    ) -> None:
        self._open_listing = open_listing
        self._dispatch_ui = dispatch_ui

    def choices(self, group: AndroidAppGroup) -> tuple[AndroidAppChoice, ...]:
        """Return user-selectable apps from the approved catalog group."""
        return android_install_choices(group)

    def request_play_listing(self, app_id: str, complete: Callable[[str | None], None]) -> None:
        """Open the selected listing and report its result on the UI thread."""
        provider = get_business_provider(app_id)
        if provider is None or not provider.android_package or not provider.install_group:
            complete("Choose an app from the list.")
            return
        Thread(target=self._open, args=(provider.android_package, complete), daemon=True).start()

    def _open(self, package: str, complete: Callable[[str | None], None]) -> None:
        error = None
        try:
            self._open_listing(package)
        except (OSError, RuntimeError, ValueError) as caught:
            error = str(caught)
        self._dispatch_ui(lambda: complete(error))
