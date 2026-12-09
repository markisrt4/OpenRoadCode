# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Resources owned by the media composition."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from common.resource_cleanup import close_resources

if TYPE_CHECKING:
    import tkinter as tk
    from collections.abc import Callable

    from apps.orcUi.adapters.managed_browser_media_player import (
        ManagedBrowserMediaPlayer,
    )
    from apps.orcUi.adapters.music_visualizer_browser import MusicVisualizerBrowser
    from apps.orcUi.composition.media_spotify_views import SpotifyFactory
    from controllers.audio.music_analysis.music_visualizer_controller import (
        MusicVisualizerController,
    )
    from controllers.image import ImageCache
    from controllers.media.song_launch_controller import SongLaunchController
    from controllers.spotify.media_preview_controller import MediaPreviewController
    from controllers.video import MusicVideoController
    from frontends.tk.media.browser_media_screen import BrowserMediaScreen
    from frontends.tk.media.music_visualizer_screen import MusicVisualizerScreen


@dataclass(slots=True)
class MediaComposition:
    """! @brief Retain media screens and close their browser, controller, and settings resources."""

    music_video_controller: MusicVideoController
    song_launch_controller: SongLaunchController
    trending_youtube_player: ManagedBrowserMediaPlayer
    trending_spotify_factory: SpotifyFactory
    home_factory: Callable[[tk.Misc], tk.Widget]
    home_visualizer_factory: Callable[[tk.Misc], tk.Widget] | None
    visualizer: MusicVisualizerScreen | BrowserMediaScreen
    visualizer_runtime: MusicVisualizerController | MusicVisualizerBrowser
    unsubscribe_online: Callable[[], None] = lambda: None
    preview: MediaPreviewController | None = None
    close_spotify_presentations: Callable[[], None] = lambda: None
    close_spotify_accounts: Callable[[], None] = lambda: None

    configure_spotify: Callable[[], None] | None = None
    close_spotify_configuration: Callable[[], None] = lambda: None

    _closed: bool = field(default=False, init=False)

    def close(self) -> None:
        """! @brief Close owned media resources once and attempt the remaining cleanup after a
            failure.
        @param self Instance of MediaComposition.
        """
        if self._closed:
            return
        self._closed = True
        close_resources(
            self.unsubscribe_online,
            self.preview.close if self.preview is not None else lambda: None,
            self.close_spotify_accounts,
            self.close_spotify_presentations,
            self.visualizer.hide,
            self.visualizer_runtime.close,
            self.music_video_controller.stop_video,
        )


def preview_artwork(image_cache: ImageCache, url: str) -> bytes:
    """! @brief Encode cached preview artwork and release the image resource.
    @param image_cache Shared cache from which preview artwork is loaded.
    @param url URL of the requested remote artwork.
    @return Encoded PNG artwork bytes.
    """
    image = image_cache.get(url, width=56, height=56)
    try:
        output = io.BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()
    finally:
        image.close()
