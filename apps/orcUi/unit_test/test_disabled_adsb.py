"""! @brief Disabled ADS-B lifecycle regression coverage."""

from unittest.mock import Mock

import pytest

from apps.orcUi.adapters.adsb_control import OrcUiAdsbControl


def test_disabled_adsb_blocks_hardware_and_browser(monkeypatch):
    """! @brief Verify that disabled ADS-B blocks hardware and browser.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    monkeypatch.setenv("ORC_NO_ADSB", "1")
    managed = Mock()
    control = OrcUiAdsbControl(set_managed_tracking=managed, managed_tracking=managed)
    assert not control.running
    assert not control.tracking
    assert not control.set_tracking(True)
    assert not control.set_tracking(False)
    with pytest.raises(RuntimeError, match="unavailable"):
        control.assert_available()
    with pytest.raises(RuntimeError, match="native navigation map"):
        control.launch(":99")
    control.stop(":99")
    managed.assert_not_called()
