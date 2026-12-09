# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Adapt AppRuntimeManager browser launchers to the media-player contract."""

from __future__ import annotations

import logging
from collections.abc import Callable

from apps.launchers.browser_launcher import BrowserKioskLauncher
from common.logging.structured import current_operation, event, operation
from controllers.application_runtime import AppRuntimeManager

LOGGER = logging.getLogger("media.browser")


class ManagedBrowserMediaPlayer:
    """! @brief Route media browser lifecycle through the shared application runtime."""

    def __init__(
        self,
        manager: AppRuntimeManager,
        key: str,
        *,
        resolve_target: Callable[[str], str],
        preferred_color_scheme: Callable[[], str] | None = None,
        network_allowed: Callable[[], bool] = lambda: True,
    ) -> None:
        """! @brief Bind one browser launcher and its network and appearance policies.
        @param self Instance of ManagedBrowserMediaPlayer.
        @param manager Shared application runtime that owns the browser process.
        @param key Runtime registration key for the browser launcher.
        @param resolve_target Converts a media target to a browser URL.
        @param preferred_color_scheme Optional callback supplying the current browser color
            scheme.
        @param network_allowed Predicate checked before and after browser launch.
        """
        self._network_allowed = network_allowed
        self._manager = manager
        self._key = key
        self._resolve_target = resolve_target
        self._preferred_color_scheme = preferred_color_scheme

    def play(
        self,
        target: str,
        *,
        display: str,
        window_position: tuple[int, int] | None = None,
        window_size: tuple[int, int] | None = None,
    ) -> bool:
        """! @brief Launch a media target through the shared X11 runtime manager.
        @param self Instance of ManagedBrowserMediaPlayer.
        @param target Media target passed to the configured resolver.
        @param display X11 display on the media-player interface. The runtime selects the actual
            display.
        @param window_position X11 window origin in pixels, applied with window_size.
        @param window_size X11 window width and height in pixels, applied with window_position.
        @return True when the browser is shown and network use is still permitted.
        @exception RuntimeError Network policy already forbids playback when the request starts.
        """
        with operation(current_operation()):
            event(
                LOGGER,
                logging.INFO,
                "browser.requested",
                "Media browser requested",
                player=self._key,
            )
            try:
                return self._play(
                    target,
                    display=display,
                    window_position=window_position,
                    window_size=window_size,
                )
            except Exception as error:
                event(
                    LOGGER,
                    logging.ERROR,
                    "browser.failed",
                    "Media browser launch failed",
                    player=self._key,
                    exception_type=type(error).__name__,
                )
                raise

    def _play(self, target: str, *, display: str, window_position=None, window_size=None) -> bool:
        del display
        if not self._network_allowed():
            raise RuntimeError("Online video unavailable in offline mode")
        launcher = self._manager.launcher(self._key, BrowserKioskLauncher)
        resolved_target = self._resolve_target(target)

        if self._manager.is_running(self._key):
            self._manager.close(self._key)

        if self._preferred_color_scheme is not None:
            launcher.set_preferred_color_scheme(self._preferred_color_scheme())
        launcher.set_url(resolved_target)
        if window_position is not None and window_size is not None:
            launcher.configure_app_window(
                position=window_position,
                size=window_size,
            )

        if not self._network_allowed():
            return False
        self._manager.show(self._key)
        if not self._network_allowed():
            self.stop()
            return False
        event(
            LOGGER,
            logging.INFO,
            "browser.show_completed",
            "Media browser show completed",
            player=self._key,
        )
        return True

    def stop(self) -> None:
        """! @brief Close the managed browser through shared runtime lifecycle policy.
        @param self Instance of ManagedBrowserMediaPlayer.
        @exception Exception Runtime teardown failed; the original exception is logged and propagated.
        """
        if self._manager.is_running(self._key):
            with operation(current_operation()):
                try:
                    self._manager.close(self._key)
                except Exception as error:
                    event(
                        LOGGER,
                        logging.ERROR,
                        "browser.stop_failed",
                        "Media browser stop failed",
                        player=self._key,
                        exception_type=type(error).__name__,
                    )
                    raise
                event(
                    LOGGER,
                    logging.INFO,
                    "browser.close_completed",
                    "Media browser close completed",
                    player=self._key,
                )

    def is_active(self) -> bool:
        """! @brief Report the browser process state from the shared runtime.
        @param self Instance of ManagedBrowserMediaPlayer.
        @return Whether the runtime reports the registered browser running.
        """
        return self._manager.is_running(self._key)
