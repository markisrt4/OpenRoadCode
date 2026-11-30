# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Metadata stays inside measured Home card bounds."""

import pytest

from frontends.tk.media.metadata_text import fit_metadata_text


@pytest.mark.parametrize("width", [1, 4, 9, 18])
@pytest.mark.parametrize("lines", [1, 2])
def test_long_metadata_fits_each_line(width: int, lines: int) -> None:
    result = fit_metadata_text(
        "A long track title with an unusuallylongword and more words",
        width,
        len,
        lines=lines,
    )

    assert len(result.splitlines()) <= lines
    assert all(len(line) <= width for line in result.splitlines())
    assert result.endswith("…")


def test_short_metadata_preserves_content_and_normalizes_whitespace() -> None:
    assert fit_metadata_text("  Artist   name\n", 20, len, lines=1) == "Artist name"


@pytest.mark.parametrize("width,lines", [(0, 2), (12, 0)])
def test_unusable_metadata_space_has_no_clipped_character(width: int, lines: int) -> None:
    assert fit_metadata_text("A title", width, len, lines=lines) == ""
