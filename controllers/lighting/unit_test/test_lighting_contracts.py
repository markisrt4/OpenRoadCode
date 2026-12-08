# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Validation and availability regressions for immutable lighting snapshots."""

from dataclasses import FrozenInstanceError
from typing import Any

import pytest

from controllers.lighting import LightingControllerIf, LightingControllerStub
from ui.lighting import (
    LightingCapabilities,
    LightingColor,
    LightingConnection,
    LightingMode,
    LightingOption,
    LightingRequestHandlerIf,
    LightingRequestHandlerStub,
    LightingState,
    LightingValidity,
)


def test_unknown_and_unavailable_state_does_not_fabricate_settings() -> None:
    unavailable = LightingState()
    assert unavailable.active_mode is LightingMode.UNKNOWN
    assert unavailable.validity is LightingValidity.UNAVAILABLE
    assert unavailable.power_enabled is None
    assert unavailable.color is None
    assert unavailable.brightness_percent is None
    unknown = LightingState(
        connection=LightingConnection.CONNECTED,
        validity=LightingValidity.UNKNOWN,
    )
    assert unknown.connected and unknown.power_enabled is None


def test_state_and_descriptors_are_immutable() -> None:
    option = LightingOption(1, "Dreaming")
    state = LightingState(capabilities=LightingCapabilities(patterns=(option,)))
    mutable_state: Any = state
    mutable_option: Any = option
    with pytest.raises(FrozenInstanceError):
        mutable_state.brightness_percent = 15
    with pytest.raises(FrozenInstanceError):
        mutable_option.identifier = 2


@pytest.mark.parametrize("value", [-1, 256, True, 1.5, "2"])
def test_rgb_rejects_invalid_values(value: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        LightingColor(0, value, 255)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("brightness_percent", -1),
        ("brightness_percent", True),
        ("color_temperature_percent", 101),
        ("color_temperature_percent", 2.5),
        ("pattern_index", 211),
        ("music_mode", 256),
        ("custom_pattern_mode", 1),
        ("custom_pattern_forward", 0),
        ("power_enabled", 1),
        ("connection", "connected"),
        ("pending_operations", ["power"]),
        ("active_mode", LightingMode.CUSTOM_PATTERN),
        ("validity", LightingValidity.CONFIRMED),
    ],
)
def test_snapshot_rejects_invalid_settings(field: str, value: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        LightingState(**{field: value})


def test_valid_bounds_and_capability_invariants() -> None:
    state = LightingState(
        color=LightingColor(0, 128, 255),
        brightness_percent=100,
        color_temperature_percent=0,
        pattern_index=210,
        music_mode=255,
        active_mode=LightingMode.STATIC_RGB,
        validity=LightingValidity.LAST_KNOWN,
        connection=LightingConnection.DISCONNECTED,
    )
    assert state.active_mode is LightingMode.STATIC_RGB
    with pytest.raises(ValueError, match="unique"):
        LightingCapabilities(patterns=(LightingOption(1, "A"), LightingOption(1, "B")))
    with pytest.raises(ValueError, match="direction"):
        LightingCapabilities(pattern_direction=True)


def test_stub_contracts_remain_usable_without_hardware() -> None:
    controller: LightingControllerIf = LightingControllerStub()
    requests: LightingRequestHandlerIf = LightingRequestHandlerStub()
    controller.connect().result()
    assert controller.current_state().connection is LightingConnection.UNAVAILABLE
    assert not controller.current_state().capabilities.power
    requests.request_color_temperature(30)
    requests.request_reconnect()
