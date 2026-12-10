# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Android implementation of semantic business POI actions."""

from __future__ import annotations

from typing import Protocol

from controllers.poi.business_provider_catalog import get_business_provider
from controllers.poi.poi_action_executor_if import PoiActionExecutorIf
from ui.navigation.poi_models import PoiAction, PoiActionKind, PoiAppAvailability, PointOfInterest


class _AndroidPoiLauncher(Protocol):
    def package_installed(self, package: str) -> bool | None: ...
    def open_uri(self, uri: str) -> None: ...
    def open_package_or_uri(self, package: str | None, uri: str) -> str: ...
    def open_android_app(self, package: str) -> str: ...
    def open_play_listing(self, package: str) -> None: ...


class AndroidPoiActionExecutor(PoiActionExecutorIf):
    """Translate semantic POI actions into Android app or web launches."""

    def __init__(self, launcher: _AndroidPoiLauncher | None = None) -> None:
        if launcher is None:
            raise ValueError("A platform launcher must be injected")
        self._launcher = launcher

    def app_availability(self, poi: PointOfInterest) -> PoiAppAvailability:
        action = next(
            (
                a
                for a in poi.actions
                if a.kind in (PoiActionKind.ORDER, PoiActionKind.OPEN_ANDROID_APP)
            ),
            None,
        )
        provider = get_business_provider(action.provider_id) if action else None
        if provider is None or not provider.android_package:
            return PoiAppAvailability.WEB_ONLY
        installed = self._launcher.package_installed(provider.android_package)
        if installed is True:
            return PoiAppAvailability.INSTALLED
        if installed is False:
            return PoiAppAvailability.NOT_INSTALLED
        return PoiAppAvailability.UNKNOWN

    def execute(self, poi: PointOfInterest, action: PoiAction) -> str:
        del poi
        if action.kind is PoiActionKind.OPEN_WEBSITE:
            if not action.uri:
                raise ValueError("OPEN_WEBSITE action requires a URI")
            self._launcher.open_uri(action.uri)
            return f"Opening {action.label.casefold()}"

        if action.kind is PoiActionKind.ORDER:
            provider = get_business_provider(action.provider_id)
            if provider is None or not provider.order_url:
                raise ValueError(f"No ordering destination for provider {action.provider_id!r}")
            destination = self._launcher.open_package_or_uri(
                provider.android_package,
                provider.order_url,
            )
            return f"Opening {action.label.casefold()} in {destination}"

        if action.kind in {PoiActionKind.OPEN_ANDROID_APP, PoiActionKind.OPEN_PLAY_LISTING}:
            provider = get_business_provider(action.provider_id)
            if provider is None or not provider.android_package:
                raise ValueError("No verified Android app for this business")
            if action.kind is PoiActionKind.OPEN_PLAY_LISTING:
                self._launcher.open_play_listing(provider.android_package)
                return "Opening Google Play"
            destination = self._launcher.open_android_app(provider.android_package)
            return f"Opening {destination}"

        raise ValueError(f"Unsupported external POI action: {action.kind.name}")
