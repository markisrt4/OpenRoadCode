# SPDX-License-Identifier: MIT
"""! @brief Native ADS-B control lifecycle coverage."""

from unittest.mock import Mock

import pytest

from apps.orcUi.adapters.adsb_control import OrcUiAdsbControl


def test_managed_tracking_delegates_lifecycle(monkeypatch):
    """! @brief Verify that managed tracking delegates lifecycle.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    monkeypatch.delenv("ORC_NO_ADSB", raising=False)
    transition = Mock(side_effect=lambda enabled: enabled)
    status = Mock(return_value=True)
    control = OrcUiAdsbControl(set_managed_tracking=transition, managed_tracking=status)
    control.assert_available()
    assert control.set_tracking(True)
    assert control.tracking
    control.stop(":99")
    transition.assert_called_once_with(True)
    assert not control.set_tracking(False)


def test_unmanaged_tracking_cannot_start(monkeypatch):
    """! @brief Verify that unmanaged tracking cannot start.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    monkeypatch.delenv("ORC_NO_ADSB", raising=False)
    control = OrcUiAdsbControl()
    assert not control.tracking
    with pytest.raises(RuntimeError, match="managed SDRForge"):
        control.set_tracking(True)
    assert not control.set_tracking(False)
