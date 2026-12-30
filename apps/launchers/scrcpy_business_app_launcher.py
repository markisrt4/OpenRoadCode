# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""Confirm a curated app exists before presenting its own scrcpy display."""

from forge_platform.android.applications import installed, valid_package

from ui.navigation.installed_android_app_if import InstalledAndroidAppLauncherIf


class ScrcpyBusinessAppLauncher(InstalledAndroidAppLauncherIf):
    def __init__(self, packages: dict[str, str], *, stop_viewer=lambda: None):
        self._packages = dict(packages)
        self._stop_viewer = stop_viewer

    def launch_installed_app(self, package: str, *, uri: str | None = None) -> str | None:
        if package not in self._packages or uri is not None or not valid_package(package):
            return None
        try:
            if not installed(package):
                return None
        except RuntimeError:
            return None
        # The view owns scrcpy startup; do not start/move an activity on the
        # phone's primary display while the presentation request is queued.
        return self._packages[package]

    def resume_installed_app(self, package: str) -> None:
        if package not in self._packages:
            raise ValueError("Unknown business app")

    def stop_installed_app(self, package: str) -> None:
        if package not in self._packages:
            raise ValueError("Unknown business app")
        self._stop_viewer()
