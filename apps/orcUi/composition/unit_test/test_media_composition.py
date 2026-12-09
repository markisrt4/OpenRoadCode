# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Merged media lifecycle owns both the visualizer runtime and online subscription."""

from unittest.mock import Mock

import pytest

from apps.orcUi.composition.media import MediaComposition


@pytest.mark.parametrize("hide_fails", [False, True])
def test_close_unsubscribes_and_releases_visualizer_runtime_even_if_hide_fails(hide_fails):
    """! @brief Verify that close unsubscribes and releases visualizer runtime even if hide fails.
    @param hide_fails Whether the injected hide callback raises an error.
    """
    calls = Mock()
    visualizer, runtime, video = Mock(), Mock(), Mock()
    unsubscribe = Mock()
    calls.attach_mock(unsubscribe, "unsubscribe")
    calls.attach_mock(visualizer, "visualizer")
    calls.attach_mock(runtime, "runtime")
    calls.attach_mock(video, "video")
    composition = MediaComposition(
        music_video_controller=video,
        song_launch_controller=Mock(),
        trending_youtube_player=Mock(),
        trending_spotify_factory=Mock(),
        home_factory=Mock(),
        home_visualizer_factory=None,
        visualizer=visualizer,
        visualizer_runtime=runtime,
        unsubscribe_online=unsubscribe,
    )
    if hide_fails:
        visualizer.hide.side_effect = RuntimeError("window unavailable")
        with pytest.raises(RuntimeError, match="window unavailable"):
            composition.close()
    else:
        composition.close()
    assert [call[0] for call in calls.mock_calls] == [
        "unsubscribe",
        "visualizer.hide",
        "runtime.close",
        "video.stop_video",
    ]


def test_account_cleanup_precedes_presentations_and_survives_failure():
    """! @brief Verify that account cleanup precedes presentations and survives failure."""
    calls = Mock()
    accounts = Mock(side_effect=RuntimeError("dialog unavailable"))
    presentations, visualizer, runtime, video = Mock(), Mock(), Mock(), Mock()
    calls.attach_mock(accounts, "accounts")
    calls.attach_mock(presentations, "presentations")
    calls.attach_mock(visualizer, "visualizer")
    calls.attach_mock(runtime, "runtime")
    calls.attach_mock(video, "video")
    composition = MediaComposition(
        music_video_controller=video,
        song_launch_controller=Mock(),
        trending_youtube_player=Mock(),
        trending_spotify_factory=Mock(),
        home_factory=Mock(),
        home_visualizer_factory=None,
        visualizer=visualizer,
        visualizer_runtime=runtime,
        close_spotify_accounts=accounts,
        close_spotify_presentations=presentations,
    )
    with pytest.raises(RuntimeError, match="dialog unavailable"):
        composition.close()
    composition.close()
    assert [call[0] for call in calls.mock_calls] == [
        "accounts",
        "presentations",
        "visualizer.hide",
        "runtime.close",
        "video.stop_video",
    ]


def test_preview_cleanup_failure_does_not_skip_sessions_or_visualizer():
    """! @brief Verify that preview cleanup failure does not skip sessions or visualizer."""
    preview = Mock()
    preview.close.side_effect = RuntimeError("preview failed")
    accounts, presentations, visualizer, runtime, video = (Mock() for _ in range(5))
    composition = MediaComposition(
        music_video_controller=video,
        song_launch_controller=Mock(),
        trending_youtube_player=Mock(),
        trending_spotify_factory=Mock(),
        home_factory=Mock(),
        home_visualizer_factory=None,
        visualizer=visualizer,
        visualizer_runtime=runtime,
        preview=preview,
        close_spotify_accounts=accounts,
        close_spotify_presentations=presentations,
    )
    with pytest.raises(RuntimeError, match="preview failed"):
        composition.close()
    composition.close()
    for owner in (preview, runtime):
        owner.close.assert_called_once()
    accounts.assert_called_once()
    presentations.assert_called_once()
    visualizer.hide.assert_called_once()
    video.stop_video.assert_called_once()
