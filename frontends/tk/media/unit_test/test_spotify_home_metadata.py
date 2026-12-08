# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Home summary measures metadata independently of a display server."""

from unittest.mock import Mock

from frontends.tk.media.spotify_now_playing import SpotifyNowPlaying


def test_metadata_refits_original_text_when_card_grows() -> None:
    view = SpotifyNowPlaying.__new__(SpotifyNowPlaying)
    view._text = Mock()
    view._title = Mock()
    view._artist = Mock()
    view._title_font = Mock()
    view._artist_font = Mock()
    view._title_font.measure.side_effect = len
    view._artist_font.measure.side_effect = len
    view._text.winfo_width.return_value = 14

    view._set_metadata("An unusually long track title", "An artist with a long name")

    narrow_title = view._title.set.call_args.args[0]
    assert len(narrow_title.splitlines()) == 2
    assert all(len(line) <= 10 for line in narrow_title.splitlines())
    assert view._artist.set.call_args.args[0].endswith("…")

    view._text.winfo_width.return_value = 104
    view._render_metadata()

    view._title.set.assert_called_with("An unusually long track title")
    view._artist.set.assert_called_with("An artist with a long name")
