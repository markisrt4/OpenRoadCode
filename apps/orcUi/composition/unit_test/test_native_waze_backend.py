# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Unit tests for native Waze backend."""

from unittest.mock import patch

import pytest

from apps.orcUi.composition.application import _android_panel_backends


@pytest.mark.parametrize(
    "android,tools,expected",
    [
        (False, {"waydroid"}, (True, False)),
        (False, set(), (False, False)),
        (True, {"adb", "scrcpy"}, (False, True)),
        (True, {"adb"}, (False, False)),
        (True, {"waydroid"}, (False, False)),
    ],
)
def test_installed_native_backend_is_selected_without_manual_flags(
    android, tools, expected, monkeypatch
):
    """! @brief Verify that installed native backend is selected without manual flags.
    @param android Simulated Android host state.
    @param tools Availability of the external display tools for this case.
    @param expected Expected result for this parametrized input.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    monkeypatch.delenv("ORC_WAYDROID_PANEL", raising=False)
    monkeypatch.delenv("ORC_SCRCPY_WAZE", raising=False)
    with (
        patch("apps.orcUi.composition.business_apps.os.path.exists", return_value=android),
        patch(
            "apps.orcUi.composition.business_apps.shutil.which",
            side_effect=lambda name: "/usr/bin/" + name if name in tools else None,
        ),
    ):
        assert _android_panel_backends() == expected


@pytest.mark.parametrize("android,flag", [(False, "ORC_WAYDROID_PANEL"), (True, "ORC_SCRCPY_WAZE")])
def test_explicit_opt_out_is_respected(android, flag, monkeypatch):
    """! @brief Verify that explicit opt out is respected.
    @param android Simulated Android host state.
    @param flag Command-line option exercised by the feature policy test.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    monkeypatch.setenv(flag, "0")
    with (
        patch("apps.orcUi.composition.business_apps.os.path.exists", return_value=android),
        patch("apps.orcUi.composition.business_apps.shutil.which", return_value="/usr/bin/tool"),
    ):
        assert _android_panel_backends() == (False, False)
