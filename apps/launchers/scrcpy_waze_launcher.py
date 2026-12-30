# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""Check the selected ADB device before the Waze surface starts scrcpy."""

from forge_platform.android.applications import force_stop, installed

from ui.navigation.installed_android_app_if import InstalledAndroidAppLauncherIf


class ScrcpyWazeLauncher(InstalledAndroidAppLauncherIf):
    def __init__(self, *, prepare_destination=None, stop_viewer=lambda: None):
        self._prepare_destination = prepare_destination
        self._stop_viewer = stop_viewer

    def resume_installed_app(self, package):
        """The retained viewer owns the existing Android virtual display."""

    def stop_installed_app(self, package):
        force_stop(package)
        self._stop_viewer()

    def launch_installed_app(self, package, *, uri=None):
        if package != "com.waze":
            return None
        try:
            available = installed(package)
        except RuntimeError as error:
            raise RuntimeError(f"Waze connection check failed: {error}") from error
        if not available:
            raise RuntimeError("Waze is not installed on the connected Android device.")
        if uri is not None and self._prepare_destination is None:
            return None
        if self._prepare_destination is not None:
            self._prepare_destination(uri)
        return "Waze"
