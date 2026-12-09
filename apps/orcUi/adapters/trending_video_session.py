"""! @brief Managed browser operations for Trending video."""

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Thread

from apps.orcUi.adapters.managed_browser_media_player import ManagedBrowserMediaPlayer
from controllers.media.youtube_search_resolver import first_video_url
from security.environment_variable_secret_manager import EnvironmentVariableSecretManager


class ManagedTrendingVideoSession:
    """! @brief Resolve one query and own the browser operations for its pane."""

    def __init__(self, player: ManagedBrowserMediaPlayer, query: str) -> None:
        """! @brief Queue one video lookup on a worker owned by the pane.
        @param self Instance of ManagedTrendingVideoSession.
        @param player Browser adapter used when the view is ready to play.
        @param query Search text used for lookup and as the fallback browser target.
        """
        self._player = player
        self._query = query
        self._closed = False
        self._started = False
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="trending-youtube")
        self._result = self._worker.submit(self._resolve)

    def _resolve(self) -> str:
        api_key = EnvironmentVariableSecretManager().get_secret("YOUTUBE_API_KEY")
        return first_video_url(self._query, api_key=api_key)

    def poll_target(self) -> str | None:
        """! @brief Read a finished lookup without blocking the UI thread.
        @param self Instance of ManagedTrendingVideoSession.
        @return Resolved video URL, the original query if lookup fails, or None while pending or
            closed.
        """
        if self._closed or not self._result.done():
            return None
        try:
            return self._result.result() or self._query
        except Exception:
            return self._query

    def play(self, target: str, position: tuple[int, int], size: tuple[int, int]) -> bool:
        """! @brief Show the browser for this pane unless its session has closed.
        @param self Instance of ManagedTrendingVideoSession.
        @param target Resolved video URL or fallback search text.
        @param position X11 window origin in pixels.
        @param size X11 window width and height in pixels.
        @return True if the browser adapter showed the target.
        """
        if self._closed:
            return False
        self._started = self._player.play(
            target,
            display=os.environ.get("DISPLAY", ":1"),
            window_position=position,
            window_size=size,
        )
        return self._started

    def theater(self, window_id: int) -> None:
        """! @brief Send the theater-mode shortcut to the active video browser window.
        @param self Instance of ManagedTrendingVideoSession.
        @param window_id X11 identifier of the targeted browser window.
        """
        if self._closed or not self._started:
            return
        try:
            subprocess.run(
                ["xdotool", "key", "--window", str(window_id), "t"],
                check=False,
                timeout=1,
                capture_output=True,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass

    def close(self) -> None:
        """! @brief Cancel pending lookups and stop an opened browser on a daemon thread.
        @param self Instance of ManagedTrendingVideoSession.
        """
        if self._closed:
            return
        self._closed = True
        self._worker.shutdown(wait=False, cancel_futures=True)
        if self._started:
            Thread(target=self._player.stop, name="trending-browser-close", daemon=True).start()
