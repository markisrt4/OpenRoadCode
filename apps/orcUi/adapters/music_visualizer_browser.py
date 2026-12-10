# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT
"""! @brief Own a local visualizer HTTP host and its embedded Chromium lifecycle."""

import os
from collections.abc import Callable
from pathlib import Path
from threading import Thread

from flask import Flask, send_from_directory
from werkzeug.serving import make_server

from apps.launchers.browser_launcher import BrowserKioskLauncher
from controllers.audio.music_analysis.music_analysis_session import MusicAnalysisSession
from frontends.web.audio_analysis.music_analysis_routes import create_music_analysis_routes
from frontends.web.audio_analysis.visualizer_page import VISUALIZER_HTML

WINDOW_CLASS = "openroadcode-music-visualizer"


class MusicVisualizerBrowser:
    """! @brief Application-selected host adapter consumed through BrowserMediaPlayerIf."""

    def __init__(
        self,
        session: MusicAnalysisSession,
        browser: BrowserKioskLauncher,
        *,
        color_scheme: Callable[[], str],
    ) -> None:
        """! @brief Start the loopback HTTP server on a daemon thread and bind the visualizer
            analysis routes.
        @param self Instance of MusicVisualizerBrowser.
        @param session Session exposing the audio analysis data and owning capture.
        @param browser Launcher for the embedded Chromium window.
        @param color_scheme Callback supplying light or dark presentation to the page and
            browser.
        """
        self._session = session
        self._browser = browser
        self._closed = False
        self._display = os.environ.get("DISPLAY", ":0")
        self._color_scheme = color_scheme
        app = Flask(__name__, static_folder=None)
        app.register_blueprint(create_music_analysis_routes(session))
        assets = Path(__file__).resolve().parents[3] / "frontends" / "web" / "audio_analysis"

        @app.get("/")
        def page():
            scheme = "light" if self._color_scheme() == "light" else "dark"
            return VISUALIZER_HTML.replace(
                'data-color-scheme="dark"', f'data-color-scheme="{scheme}"'
            )

        @app.get("/web-assets/audio-analysis/<path:filename>")
        def asset(filename):
            if Path(filename).suffix not in {".js", ".css"}:
                return "", 404
            return send_from_directory(assets, filename)

        self._server = make_server("127.0.0.1", 0, app, threaded=True)
        self.url = f"http://127.0.0.1:{self._server.server_port}/"
        self._thread = Thread(
            target=self._server.serve_forever, name="orc-visualizer-http", daemon=True
        )
        self._thread.start()

    def play(self, target: str, *, display: str, window_position=None, window_size=None) -> bool:
        """! @brief Stop any prior presentation and open the visualizer's loopback URL.
        @param self Instance of MusicVisualizerBrowser.
        @param target Media-player interface target. This adapter always uses its own page.
        @param display X11 display that will host Chromium.
        @param window_position Optional X11 window origin in pixels.
        @param window_size Optional window width and height in pixels.
        @return True if the browser launch returns successfully.
        @exception RuntimeError The visualizer host has already closed.
        """
        if self._closed:
            raise RuntimeError("Visualizer host is closed")
        self.stop()
        self._display = display
        self._browser.set_preferred_color_scheme(self._color_scheme())
        self._browser.set_url(self.url)
        if window_position is not None and window_size is not None:
            self._browser.configure_app_window(position=window_position, size=window_size)
        self._browser.launch(display)
        return True

    def stop(self) -> None:
        """! @brief Stop Chromium and stop the analysis session even if browser teardown fails.
        @param self Instance of MusicVisualizerBrowser.
        """
        try:
            self._browser.stop(self._display)
        finally:
            self._session.stop()

    def is_active(self) -> bool:
        """! @brief Query the visualizer browser's process state.
        @param self Instance of MusicVisualizerBrowser.
        @return Whether the launcher reports Chromium running.
        """
        return self._browser.is_running()

    def close(self) -> None:
        """! @brief Stop playback and close the local HTTP server once.
        @param self Instance of MusicVisualizerBrowser.
        """
        if self._closed:
            return
        self._closed = True
        try:
            self.stop()
        finally:
            self._server.shutdown()
            self._server.server_close()
            self._thread.join(timeout=2)
