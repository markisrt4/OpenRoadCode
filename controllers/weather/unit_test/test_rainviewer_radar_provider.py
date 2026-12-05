# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Tests for RainViewer radar frame discovery."""

from unittest.mock import Mock

import pytest

from controllers.weather.providers import RainViewerRadarProvider


class _Response:
    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict[str, object]:
        return {
            "host": "https://tilecache.rainviewer.com",
            "radar": {
                "past": [
                    {"time": 200, "path": "/v2/radar/200"},
                    {"time": 100, "path": "/v2/radar/100"},
                ]
            },
        }


def test_frames_are_normalized_and_sorted() -> None:
    session = Mock()
    session.get.return_value = _Response()
    frames = RainViewerRadarProvider(session=session).get_frames()

    assert [frame.timestamp for frame in frames] == [100, 200]
    assert frames[-1].tile_url == (
        "https://tilecache.rainviewer.com/v2/radar/200/256/{z}/{x}/{y}/2/1_0.png"
    )
    assert frames[-1].max_zoom == 7
    assert session.get.call_args.args == (RainViewerRadarProvider.URL,)
    assert session.get.call_args.kwargs == {"timeout": 10.0}


def test_invalid_tile_size_is_rejected() -> None:
    with pytest.raises(ValueError, match="tile size"):
        RainViewerRadarProvider(tile_size=128)


def test_incomplete_metadata_is_rejected() -> None:
    session = Mock()
    session.get.return_value.json.return_value = {
        "host": "https://tilecache.rainviewer.com",
        "radar": {"past": []},
    }
    with pytest.raises(ValueError, match="no usable radar frames"):
        RainViewerRadarProvider(session=session).get_frames()
