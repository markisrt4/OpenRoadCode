# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Hardware-independent color wheel geometry tests."""

from frontends.tk.widgets.color_wheel import color_at


def test_center_is_white() -> None:
    assert color_at(0, 0, 10) == (255, 255, 255)


def test_right_edge_is_red() -> None:
    assert color_at(10, 0, 10) == (255, 0, 0)


def test_outside_is_ignored() -> None:
    assert color_at(11, 0, 10) is None
    assert color_at(0, 0, 0) is None
