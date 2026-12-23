# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from __future__ import annotations

import logging
import shutil
import subprocess
import time
from pathlib import Path

from apps.launchers.external_window_manager import ExternalWindowManager, x11_environment
from apps.launchers.graphics_environment import graphics_environment
from apps.launchers.process_manager import (
    close_matching_display_apps,
    is_process_running,
    terminate_process,
)
from common.logging.lifecycle import logged_action
from common.logging.logging_paths import logging_file_path
from common.logging.structured import current_operation, event
from ui.system.app_launcher_if import AppLauncherIf, StatusCallback

LOGGER = logging.getLogger("runtime.browser")


class BrowserKioskLauncher(AppLauncherIf):
    """Launch and orchestrate one browser window on a selected X display."""

    def __init__(
        self,
        *,
        url: str,
        process_pattern: str | None = None,
        log_file: str | Path | None = None,
        browser_candidates: tuple[str, ...] = ("chromium-browser", "chromium", "google-chrome"),
        kiosk: bool = True,
        app_mode: bool = False,
        profile_path: str | Path | None = None,
        window_position: tuple[int, int] | None = None,
        window_size: tuple[int, int] | None = None,
        startup_grace_seconds: float = 0.0,
        extra_arguments: tuple[str, ...] = (),
        window_class: str | None = None,
        exclusive_group: str | None = None,
        window_manager: ExternalWindowManager | None = None,
    ) -> None:
        if kiosk and app_mode:
            raise ValueError("kiosk and app_mode cannot both be enabled")
        if startup_grace_seconds < 0:
            raise ValueError("startup_grace_seconds cannot be negative")
        self.url = url
        self.process_pattern = process_pattern or url
        self.log_file = Path(log_file or logging_file_path("openroadcode", "browser.log"))
        self.browser_candidates = browser_candidates
        self.kiosk = kiosk
        self.app_mode = app_mode
        self.profile_path = Path(profile_path).expanduser() if profile_path is not None else None
        self.window_position = window_position
        self.window_size = window_size
        self.startup_grace_seconds = startup_grace_seconds
        self.extra_arguments = extra_arguments
        self.window_class = window_class
        self.exclusive_group = exclusive_group
        self._window_manager = window_manager or ExternalWindowManager()
        self._process: subprocess.Popen[str] | None = None
        self._window_id: str | None = None
        self._hidden = False
        self._launch_operation_id: str | None = None
        self._color_scheme: str | None = None

    def set_url(self, url: str) -> None:
        """Change the URL used by the next browser launch."""
        if not url.strip():
            raise ValueError("url must be non-empty")
        if self.is_running():
            raise RuntimeError("Cannot change browser URL while it is running")
        self.url = url

    def set_color_scheme(self, value: str | None) -> None:
        """Set a light/dark GTK hint for the next browser launch."""
        if value not in (None, "light", "dark"):
            raise ValueError("color scheme must be 'light', 'dark', or None")
        self._color_scheme = value

    def set_preferred_color_scheme(self, scheme: str) -> None:
        """Tell Chromium which CSS/browser color scheme ORC currently uses."""
        normalized = scheme.strip().lower()
        if normalized not in {"dark", "light"}:
            raise ValueError(f"Unsupported browser color scheme: {scheme}")
        if self.is_running():
            raise RuntimeError("Cannot change browser color scheme while it is running")

        arguments = [
            argument
            for argument in self.extra_arguments
            if not argument.startswith("--blink-settings=preferredColorScheme=")
            and argument != "--force-dark-mode"
        ]
        # Blink's PreferredColorScheme enum is dark=0, light=1. This drives
        # prefers-color-scheme for sites such as YouTube. Chromium's own chrome
        # also needs force-dark-mode when ORC is dark.
        arguments.append(
            "--blink-settings=preferredColorScheme=0"
            if normalized == "dark"
            else "--blink-settings=preferredColorScheme=1"
        )
        if normalized == "dark":
            arguments.append("--force-dark-mode")
        self.extra_arguments = tuple(arguments)

    def is_running(self) -> bool:
        if self._process is not None:
            return_code = self._process.poll()
            if return_code is None:
                return True
            fields = {
                "child_pid": self._process.pid if type(self._process.pid) is int else None,
                "exit_code": return_code if type(return_code) is int else None,
            }
            if self._launch_operation_id:
                fields["operation_id"] = self._launch_operation_id
            event(
                LOGGER,
                logging.INFO if return_code == 0 else logging.WARNING,
                "browser.exited",
                "Owned browser process exit observed",
                **fields,
            )
            self._process = None
            self._window_id = None
            self._hidden = False
        return is_process_running(self.process_pattern)

    def configure_app_window(self, *, position: tuple[int, int], size: tuple[int, int]) -> None:
        width, height = size
        if width <= 0 or height <= 0:
            raise ValueError("size values must be positive")
        self.kiosk = False
        self.app_mode = True
        self.window_position = position
        self.window_size = size
        self.startup_grace_seconds = max(self.startup_grace_seconds, 0.2)

    def configure_kiosk_window(self, *, position: tuple[int, int], size: tuple[int, int]) -> None:
        """Configure a fullscreen-style kiosk browser window."""
        width, height = size
        if width <= 0 or height <= 0:
            raise ValueError("size values must be positive")
        self.kiosk = True
        self.app_mode = False
        self.window_position = position
        self.window_size = size
        self.startup_grace_seconds = max(self.startup_grace_seconds, 0.2)

    def send_key(self, remote_display: str, key: str) -> bool:
        """Send a key chord to this browser's current X11 window."""
        if not self.is_running():
            return False
        self._ensure_window_id(remote_display)
        return self._window_manager.send_key(
            display=remote_display,
            window_id=self._window_id,
            key=key,
            window_class=self.window_class,
        )

    @logged_action("runtime.browser", "browser.action", "launch")
    def launch(self, remote_display: str, set_status: StatusCallback = None) -> None:
        if self.is_running():
            self.show(remote_display, set_status)
            return
        self._window_id = None
        self._hidden = False
        browser_path = self._find_browser()
        environment = graphics_environment(x11_environment(remote_display))
        # Importing opencv-python mutates the parent process environment to point
        # at its bundled Qt plugins. External browsers must use their system UI
        # libraries; inheriting OpenCV's private xcb plugin makes Chrome abort.
        environment.pop("QT_QPA_PLATFORM_PLUGIN_PATH", None)
        environment.pop("QT_QPA_FONTDIR", None)
        if self._color_scheme == "dark":
            environment["GTK_THEME"] = "Adwaita:dark"
        elif self._color_scheme == "light":
            environment["GTK_THEME"] = "Adwaita"
        command = [
            browser_path,
            "--noerrdialogs",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-infobars",
            "--disable-session-crashed-bubble",
            "--disable-restore-session-state",
            "--password-store=basic",
        ]
        if self.kiosk:
            command.append("--kiosk")
        if self.app_mode:
            if self.window_position is not None and self.window_size is not None:
                command.extend(
                    ("--ozone-platform=x11", "--no-first-run", "--no-default-browser-check")
                )
            command.append(f"--app={self.url}")
        if self.profile_path is not None:
            self.profile_path.mkdir(parents=True, exist_ok=True)
            self.profile_path.chmod(0o700)
            self._remove_stale_profile_singleton()
            command.append(f"--user-data-dir={self.profile_path}")
        if self.window_position is not None:
            x, y = self.window_position
            command.append(f"--window-position={x},{y}")
        if self.window_size is not None:
            width, height = self.window_size
            if width <= 0 or height <= 0:
                raise ValueError("window_size values must be positive")
            command.append(f"--window-size={width},{height}")
        command.extend(self.extra_arguments)
        if self.window_class is not None:
            command.append(f"--class={self.window_class}")
        if not self.app_mode:
            command.append(self.url)
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        log_handle = self.log_file.open("a", encoding="utf-8")
        try:
            self._launch_operation_id = current_operation()
            self._process = subprocess.Popen(
                command,
                env=environment,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                text=True,
            )
            event(
                LOGGER,
                logging.INFO,
                "browser.spawned",
                "Owned browser process spawned",
                child_pid=self._process.pid if type(self._process.pid) is int else None,
            )
        finally:
            log_handle.close()
        if self.startup_grace_seconds:
            time.sleep(self.startup_grace_seconds)
            return_code = self._process.poll()
            if return_code is not None:
                event(
                    LOGGER,
                    logging.ERROR,
                    "browser.startup_exited",
                    "Browser exited during startup",
                    child_pid=self._process.pid if type(self._process.pid) is int else None,
                    exit_code=return_code if type(return_code) is int else None,
                )
                self._process = None
                raise RuntimeError(
                    f"Browser exited during startup (status {return_code}); see {self.log_file}"
                )
        self._fit_app_window(remote_display)
        _status(set_status, f"Browser launched on {remote_display}")

    def show(self, remote_display: str, set_status: StatusCallback = None) -> bool:
        if not self.is_running():
            return False
        self._activate_existing_window(remote_display)
        self._hidden = False
        _status(set_status, "Browser window activated")
        return True

    def hide(self, remote_display: str, set_status: StatusCallback = None) -> bool:
        if not self.is_running():
            return False
        self._ensure_window_id(remote_display)
        hidden = self._window_manager.hide(display=remote_display, window_id=self._window_id)
        if hidden:
            self._hidden = True
            _status(set_status, "Browser hidden")
        return hidden

    @logged_action("runtime.browser", "browser.action", "stop", success_level=logging.DEBUG)
    def stop(
        self,
        remote_display: str,
        set_status: StatusCallback = None,
        *,
        owned_process_only: bool = False,
    ) -> None:
        """! @brief Stop the browser process or only processes owned by this launcher.

        @param remote_display Target display for browser cleanup.
        @param set_status Optional callback for status updates.
        @param owned_process_only Restrict cleanup to this launcher\'s browser process.
        """
        if owned_process_only:
            # Dedicated embedded profiles are launched in their own session.
            # Avoid the interactive-window grace period and global /proc scan.
            if self._process is not None:
                if self._process.poll() is None:
                    terminate_process(self._process, timeout_seconds=1.0)
                else:
                    # A wrapper may have exited while its browser survives.
                    close_matching_display_apps(
                        display=remote_display, patterns=(self.process_pattern,)
                    )
            self._process = None
            self._window_id = None
            self._hidden = False
            _status(set_status, "Browser stopped")
            return
        process = self._process
        closed_normally = False
        if process is not None:
            close_requested = self._close_app_window(remote_display)
            if close_requested:
                self._wait_for_process_exit(process)
                closed_normally = process.poll() is not None
        if process is not None and not closed_normally:
            terminate_process(process)
        self._process = None
        self._window_id = None
        self._hidden = False
        if not closed_normally:
            close_matching_display_apps(display=remote_display, patterns=(self.process_pattern,))
        self._wait_for_profile_exit()
        _status(set_status, "Browser stopped")

    def toggle(self, remote_display: str, set_status: StatusCallback = None) -> bool:
        if self.is_running() and not self._hidden:
            if self.hide(remote_display, set_status):
                return False
            self.stop(remote_display, set_status)
            return False
        if self.is_running():
            return self.show(remote_display, set_status)
        self.launch(remote_display, set_status)
        return True

    def _wait_for_profile_exit(self) -> None:
        """Do not race Chromium's profile singleton after fallback termination."""
        if self.profile_path is None:
            return
        deadline = time.monotonic() + 1.0
        while is_process_running(self.process_pattern):
            if time.monotonic() >= deadline:
                raise RuntimeError("Browser profile is still running; refusing to reopen it")
            time.sleep(0.05)

    def _close_app_window(self, display: str) -> bool:
        return self._window_manager.close(display=display, window_id=self._window_id)

    @staticmethod
    def _wait_for_process_exit(
        process: subprocess.Popen[str], timeout_seconds: float = 3.0
    ) -> None:
        try:
            process.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            pass

    def _remove_stale_profile_singleton(self) -> None:
        if self.profile_path is None:
            return
        socket_path = self.profile_path / "SingletonSocket"
        if not socket_path.is_symlink() or socket_path.exists():
            return
        for name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
            try:
                (self.profile_path / name).unlink(missing_ok=True)
            except OSError:
                pass

    def _find_browser(self) -> str:
        for candidate in self.browser_candidates:
            browser = shutil.which(candidate)
            if browser:
                return browser
        names = ", ".join(self.browser_candidates)
        raise RuntimeError(f"No supported browser found in PATH. Tried: {names}")

    def _fit_app_window(self, display: str) -> None:
        if (
            not (self.app_mode or self.kiosk)
            or self.window_class is None
            or self.window_position is None
            or self.window_size is None
        ):
            return
        self._window_id = self._window_manager.fit(
            display=display,
            window_class=self.window_class,
            position=self.window_position,
            size=self.window_size,
        )

    def _ensure_window_id(self, display: str) -> None:
        if self._window_id is None and self.window_class is not None:
            self._window_id = self._window_manager.wait_for_window_id(
                display=display, window_class=self.window_class
            )

    def _activate_existing_window(self, display: str) -> None:
        if self.window_class is None:
            return
        self._window_id = self._window_manager.activate(
            display=display, window_class=self.window_class
        )


def _status(callback: StatusCallback, message: str) -> None:
    if callback is not None:
        callback(message)
