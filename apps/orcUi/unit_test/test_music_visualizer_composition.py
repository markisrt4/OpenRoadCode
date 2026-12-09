# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Unit tests for music visualizer composition."""

import pytest

from apps.orcUi.composition.music_visualizer import (
    MusicVisualizerSource,
    create_music_visualizer_session,
    selected_music_visualizer_source,
)


def test_visualizer_source_defaults_to_simulated(monkeypatch):
    """! @brief Verify that visualizer source defaults to simulated.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    monkeypatch.delenv("OPENROAD_MUSIC_VISUALIZER_SOURCE", raising=False)
    assert selected_music_visualizer_source() is MusicVisualizerSource.SIMULATED


def test_simulated_source_requires_no_real_audio_session():
    """! @brief Verify that simulated source requires no real audio session."""
    assert (
        create_music_visualizer_session(
            lambda _frame: None,
            source=MusicVisualizerSource.SIMULATED,
        )
        is None
    )


def test_invalid_visualizer_source_is_rejected(monkeypatch):
    """! @brief Verify that invalid visualizer source is rejected.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    monkeypatch.setenv("OPENROAD_MUSIC_VISUALIZER_SOURCE", "cassette-deck")
    with pytest.raises(ValueError, match="OPENROAD_MUSIC_VISUALIZER_SOURCE"):
        selected_music_visualizer_source()


def test_android_source_uses_shared_session_and_android_capture(monkeypatch):
    """! @brief Verify that Android source uses shared session and Android capture.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    import apps.orcUi.composition.music_visualizer as composition
    from controllers.audio.music_analysis.music_analysis_session import PushAudioCapture

    capture = PushAudioCapture()
    sizes = []

    def android_capture(*, block_size):
        sizes.append(block_size)
        return capture

    monkeypatch.setattr(composition, "AndroidPlaybackAudioCapture", android_capture)
    monkeypatch.setenv("OPENROAD_MUSIC_VISUALIZER_BLOCK_SIZE", "4096")
    session = create_music_visualizer_session(
        lambda frame: None, source=MusicVisualizerSource.ANDROID_PLAYBACK
    )
    try:
        session.start()
        assert session.is_running
        assert sizes == [4096]
    finally:
        session.close()
    assert not capture.is_running


def test_real_capture_rejects_incomplete_fft_blocks(monkeypatch):
    """! @brief Verify that real capture rejects incomplete fft blocks.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    monkeypatch.setenv("OPENROAD_MUSIC_VISUALIZER_BLOCK_SIZE", "512")
    with pytest.raises(ValueError, match=">= 2048"):
        create_music_visualizer_session(lambda frame: None, source=MusicVisualizerSource.PIPEWIRE)


def test_termux_browser_defaults_to_android_playback_without_starting_capture(monkeypatch):
    """! @brief Verify that Termux browser defaults to Android playback without starting capture.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    from unittest.mock import Mock

    from apps.orcUi.composition.music_visualizer import create_browser_visualizer
    from ui.theme import ThemeMode

    monkeypatch.delenv("OPENROAD_MUSIC_VISUALIZER_SOURCE", raising=False)
    monkeypatch.setenv("TERMUX_VERSION", "test")
    monkeypatch.setattr("apps.launchers.browser_launcher.BrowserKioskLauncher", Mock)
    host = create_browser_visualizer(Mock(theme_mode=ThemeMode.DARK))
    try:
        assert host._session.state()["source"] == "android-playback"
        assert not host._session.state()["running"]
    finally:
        host.close()


def test_explicit_browser_source_choice_is_preserved_on_termux(monkeypatch):
    """! @brief Verify that explicit browser source choice is preserved on Termux.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    from unittest.mock import Mock

    from apps.orcUi.composition.music_visualizer import create_browser_visualizer
    from ui.theme import ThemeMode

    monkeypatch.setenv("OPENROAD_MUSIC_VISUALIZER_SOURCE", "simulated")
    monkeypatch.setenv("TERMUX_VERSION", "test")
    monkeypatch.setattr("apps.launchers.browser_launcher.BrowserKioskLauncher", Mock)
    host = create_browser_visualizer(Mock(theme_mode=ThemeMode.DARK))
    try:
        assert host._session.state()["source"] is None
    finally:
        host.close()


def test_browser_visualizer_construction_failure_stops_analysis(monkeypatch):
    """! @brief Verify that browser visualizer construction failure stops analysis.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    from unittest.mock import Mock

    import pytest

    from apps.orcUi.composition.music_visualizer import create_browser_visualizer
    from ui.theme import ThemeMode

    session = Mock()
    monkeypatch.setattr(
        "controllers.audio.music_analysis.music_analysis_session.MusicAnalysisSession",
        lambda _sources: session,
    )
    monkeypatch.setattr("apps.launchers.browser_launcher.BrowserKioskLauncher", Mock)
    monkeypatch.setattr(
        "apps.orcUi.adapters.music_visualizer_browser.MusicVisualizerBrowser",
        Mock(side_effect=RuntimeError("host failed")),
    )
    with pytest.raises(RuntimeError, match="host failed"):
        create_browser_visualizer(Mock(theme_mode=ThemeMode.DARK))
    session.stop.assert_called_once_with()
