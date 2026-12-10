"""! @brief Shell presentation helpers retain the established volume readout."""

import pytest

from apps.orcUi.frontend.tk.shell_construction import format_volume


@pytest.mark.parametrize(
    "percent,muted,expected",
    [(None, False, "🔊 --"), (30.0, False, "🔊 30%"), (0.0, True, "🔇 0%")],
)
def test_volume_readout_handles_unknown_and_muted(percent, muted, expected):
    """! @brief Verify that volume readout handles unknown and muted.
    @param percent Test volume in percent.
    @param muted Mute value provided by the selected test case.
    @param expected Expected result for this parametrized input.
    """
    assert format_volume(percent, muted) == expected
