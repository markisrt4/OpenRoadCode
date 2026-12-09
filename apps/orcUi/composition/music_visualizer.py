# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""! @brief Compose ORC music visualizer analysis sources."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from typing import TYPE_CHECKING

from common.resource_cleanup import ResourceCleanup
from controllers.audio.capture import AndroidPlaybackAudioCapture, PipewireAudioCapture
from controllers.audio.music_analysis.music_visualizer_session import MusicVisualizerSession
from ui.music_visualizer import MusicVisualizerSource, VisualizerFrame
from ui.theme import ThemeBundle

if TYPE_CHECKING:
    from apps.orcUi.adapters.music_visualizer_browser import MusicVisualizerBrowser
    from controllers.audio.music_analysis.music_visualizer_controller import (
        MusicVisualizerController,
    )


def home_spectrum_factory(
    theme: Callable[[], ThemeBundle],
    runtime: MusicVisualizerController | MusicVisualizerBrowser,
    on_open: Callable[[], None],
) -> Callable[[tk.Misc], tk.Widget]:
    """! @brief Bind the shared Home spectrum strip.
    @param theme Current UI theme used for rendering.
    @param runtime Runtime resources owned by the associated application feature.
    @param on_open Callback invoked when the user opens the associated view.
    @return Factory attaching the shared analysis strip to its Tk parent.
    """
    from frontends.tk.media.home_spectrum_bar import HomeSpectrumBar

    def create(parent: tk.Misc) -> tk.Widget:
        return HomeSpectrumBar(parent, controller=runtime, theme_bundle=theme, on_open=on_open)

    return create


def selected_music_visualizer_source() -> MusicVisualizerSource:
    """! @brief Return the configured visualizer source.

    The simulated source remains the safe default so Android/Termux does not
    accidentally try to start a PipeWire backend that is unavailable there.
    @return The configured visualizer source.
    @exception ValueError The configured visualization source is unsupported.
    """
    if os.environ.get("ORC_NO_AUDIO") == "1":
        return MusicVisualizerSource.SIMULATED
    raw = os.getenv("OPENROAD_MUSIC_VISUALIZER_SOURCE", MusicVisualizerSource.SIMULATED.value)
    try:
        return MusicVisualizerSource(raw.strip().lower())
    except ValueError as exc:
        supported = ", ".join(source.value for source in MusicVisualizerSource)
        raise ValueError(
            f"Unsupported OPENROAD_MUSIC_VISUALIZER_SOURCE '{raw}'; expected one of: {supported}"
        ) from exc


def selected_native_visualizer_source() -> MusicVisualizerSource:
    """! @brief Prefer consented phone playback on Termux unless explicitly overridden.
    @return Selected capture source, with the platform default applied.
    """
    if os.environ.get("ORC_NO_AUDIO") == "1":
        return MusicVisualizerSource.SIMULATED
    android = (
        os.getenv("TERMUX_VERSION")
        or os.getenv("ANDROID_ROOT")
        or os.getenv("PREFIX", "").startswith("/data/data/com.termux/")
    )
    if android and "OPENROAD_MUSIC_VISUALIZER_SOURCE" not in os.environ:
        return MusicVisualizerSource.ANDROID_PLAYBACK
    return selected_music_visualizer_source()


def _pipewire_block_size() -> int:
    """Return the configured PipeWire capture block size."""
    raw = os.getenv("OPENROAD_MUSIC_VISUALIZER_BLOCK_SIZE", "2048")
    try:
        block_size = int(raw)
    except ValueError as exc:
        raise ValueError(
            f"OPENROAD_MUSIC_VISUALIZER_BLOCK_SIZE must be an integer, got '{raw}'"
        ) from exc
    if block_size < 2048:
        raise ValueError("OPENROAD_MUSIC_VISUALIZER_BLOCK_SIZE must be >= 2048")
    return block_size


def create_music_visualizer_session(
    callback: Callable[[VisualizerFrame], None],
    *,
    source: MusicVisualizerSource | None = None,
) -> MusicVisualizerSession | None:
    """! @brief Create the selected real-audio session, or None for simulation.
    @param callback Callback invoked for the supplied event or state.
    @param source Selected data source or feature mode.
    @return Analysis session for real PCM input, or None for simulated visualization.
    """
    selected = source or selected_music_visualizer_source()
    if os.environ.get("ORC_NO_AUDIO") == "1" or selected is MusicVisualizerSource.SIMULATED:
        return None

    target = os.getenv("OPENROAD_MUSIC_VISUALIZER_PIPEWIRE_TARGET") or None
    block_size = _pipewire_block_size()

    def capture_factory():
        if selected is MusicVisualizerSource.ANDROID_PLAYBACK:
            return AndroidPlaybackAudioCapture(block_size=block_size)
        return PipewireAudioCapture(target=target, block_size=block_size)

    return MusicVisualizerSession(capture_factory, callback)


def create_browser_visualizer(app):
    """! @brief Wire shared analysis and the ORC-selected browser host.
    @param app Integrated ORC shell receiving the screen or runtime binding.
    """
    import shutil

    from apps.launchers.browser_launcher import BrowserKioskLauncher
    from apps.orcUi.adapters.music_visualizer_browser import WINDOW_CLASS, MusicVisualizerBrowser
    from common.xdg_paths import openroadcode_data_dir
    from controllers.audio.music_analysis.music_analysis_session import (
        MusicAnalysisSession,
        PushAudioCapture,
    )
    from ui.theme import ThemeMode

    sources = {"browser": PushAudioCapture}
    size = _pipewire_block_size()
    target = os.getenv("OPENROAD_MUSIC_VISUALIZER_PIPEWIRE_TARGET") or None
    if shutil.which("pw-record"):
        sources["linux-pipewire"] = lambda: PipewireAudioCapture(target=target, block_size=size)
    if (
        os.getenv("TERMUX_VERSION")
        or os.getenv("ANDROID_ROOT")
        or os.getenv("PREFIX", "").startswith("/data/data/com.termux/")
    ):
        sources["android-playback"] = lambda: AndroidPlaybackAudioCapture(block_size=size)
    with ResourceCleanup() as cleanup:
        session = MusicAnalysisSession(sources)
        cleanup.callback(lambda: session.stop())
        selected = selected_music_visualizer_source()
        if "OPENROAD_MUSIC_VISUALIZER_SOURCE" not in os.environ and "android-playback" in sources:
            selected = MusicVisualizerSource.ANDROID_PLAYBACK
        name = {
            MusicVisualizerSource.PIPEWIRE: "linux-pipewire",
            MusicVisualizerSource.ANDROID_PLAYBACK: "android-playback",
        }.get(selected)
        if name in sources:
            session.select(name)
        browser = BrowserKioskLauncher(
            url="about:blank",
            process_pattern="music-visualizer-browser",
            kiosk=False,
            app_mode=True,
            profile_path=openroadcode_data_dir("music-visualizer-browser"),
            window_class=WINDOW_CLASS,
        )
        host = MusicVisualizerBrowser(
            session,
            browser,
            color_scheme=lambda: "dark" if app.theme_mode is ThemeMode.DARK else "light",
        )
        cleanup.release()
        return host
