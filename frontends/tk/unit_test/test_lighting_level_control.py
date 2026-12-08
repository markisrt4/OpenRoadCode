# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Keep lighting level input independent of scrolling and state refreshes."""

from unittest.mock import Mock, patch

from frontends.tk.lighting.lighting_level_control import LightingLevelControl


def test_level_changes_only_on_enabled_user_input() -> None:
    slider = LightingLevelControl.__new__(LightingLevelControl)
    slider._value = None
    slider._enabled = False
    slider._change = Mock()
    with patch.object(slider, "configure"), patch.object(slider, "_redraw"):
        slider._submit(50)
        slider.show_level(70, enabled=True)
        slider._change.assert_not_called()

        slider._step(5)
        slider._submit(110)
        slider._step(5)
        slider._submit(-10)
        assert [call.args for call in slider._change.call_args_list] == [(75,), (100,), (0,)]

        slider.set_available(False)
        slider._submit(50)
        assert slider._change.call_count == 3
