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
        *,
        installed_packages: Callable[[], set[str]] = set,
        open_app: Callable[[str], None] | None = None,
    ) -> None:
        self._open_listing = open_listing
        self._dispatch_ui = dispatch_ui
        self._installed_packages = installed_packages
        self._open_app = open_app

    def choices(self, group: AndroidAppGroup) -> tuple[AndroidAppChoice, ...]:
        """Return user-selectable apps from the approved catalog group."""
        return android_install_choices(group)

    def request_play_listing(self, app_id: str, complete: Callable[[str | None], None]) -> None:
        """Open the selected listing and report its result on the UI thread."""
        self._dispatch(app_id, self._open_listing, complete)

    def request_open_app(self, app_id: str, complete: Callable[[str | None], None]) -> None:
        """Launch an installed catalog app without handing off to Play."""
        if self._open_app is None:
            complete("Android apps are unavailable.")
            return
        self._dispatch(app_id, self._open_app, complete)

    def _dispatch(
        self, app_id: str, action: Callable[[str], None], complete: Callable[[str | None], None]
    ) -> None:
        provider = get_business_provider(app_id)
        if provider is None or not provider.android_package or not provider.install_group:
            complete("Choose an app from the list.")
            return
        Thread(
            target=self._open, args=(action, provider.android_package, complete), daemon=True
        ).start()

    def _open(
        self, action: Callable[[str], None], package: str, complete: Callable[[str | None], None]
    ) -> None:
        error = None
        try:
            action(package)
        except (OSError, RuntimeError, ValueError) as caught:
            error = str(caught)
        self._dispatch_ui(lambda: complete(error))

    def request_installed(
        self,
        group: AndroidAppGroup,
        complete: Callable[[tuple[AndroidAppChoice, ...], str | None], None],
    ) -> None:
        """Read Waydroid's app list on a worker."""

        def discover() -> None:
            choices: tuple[AndroidAppChoice, ...] = ()
            error = None
            try:
                installed = self._installed_packages()
                choices = tuple(
                    choice
                    for choice in self.choices(group)
                    if (provider := get_business_provider(choice.app_id)) is not None
                    and provider.android_package in installed
                )
            except (OSError, RuntimeError, ValueError) as caught:
                error = str(caught)
            self._dispatch_ui(lambda: complete(choices, error))

        Thread(target=discover, daemon=True).start()
