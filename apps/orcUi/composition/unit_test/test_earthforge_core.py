# SPDX-License-Identifier: MIT
"""! @brief Exercise EarthForge composition without native surfaces or transports."""

import math
from contextlib import ExitStack
from unittest.mock import Mock, patch

import pytest

from apps.orcUi.composition.core import create_core_composition
from ui.theme import ThemeMode


@pytest.fixture
def factories():
    """! @brief Isolate core acquisition boundaries and yield mock factories."""
    names = (
        "EarthForgeCommandPublisher",
        "MapRendererClient",
        "EarthForgeMapRuntime",
        "MapRuntime",
        "MapCameraRuntime",
        "NavigationCommandClient",
        "NavigationRouteRequestHandler",
        "SystemLifecycleController",
        "OrcUiApp",
        "ShellConnectivityController",
        "StateIngressRuntime",
        "ZeroMqPublisher",
        "ZeroMqSubscriber",
        "TripRuntime",
        "create_power_button",
        "create_rotary_input",
    )
    with ExitStack() as stack:
        stack.enter_context(
            patch.dict("os.environ", {"ORC_MAP_BACKEND": "earthforge", "ORC_NO_AUDIO": "1"})
        )
        mocks = {
            name: stack.enter_context(patch(f"apps.orcUi.composition.core.{name}"))
            for name in names
        }
        mocks["MapCameraRuntime"].return_value.current_position = None
        mocks["create_power_button"].return_value = None
        mocks["create_rotary_input"].return_value = None
        mocks["ZeroMqPublisher"].side_effect = lambda *args: Mock()
        yield mocks


def test_earthforge_core_owns_renderer_and_publisher(factories):
    """! @brief Verify native wiring and exactly-once shutdown.
    @param factories Isolated core factories.
    """
    core = create_core_composition()
    publisher = factories["EarthForgeCommandPublisher"].return_value
    camera = factories["MapCameraRuntime"].return_value
    runtime = factories["EarthForgeMapRuntime"].return_value
    factories["EarthForgeCommandPublisher"].assert_called_once_with()
    factories["MapRendererClient"].assert_called_once_with(publisher=publisher)
    factories["MapCameraRuntime"].assert_called_once_with(
        renderer_client=factories["MapRendererClient"].return_value,
        zoom_level=16.5,
        pitch_rad=math.radians(45.0),
        follow_enabled=True,
    )
    factories["MapRuntime"].assert_not_called()
    factories["EarthForgeMapRuntime"].assert_called_once()
    args, kwargs = factories["EarthForgeMapRuntime"].call_args
    assert args == (publisher,)
    assert kwargs["initial_view"] == (0.0, 0.0, 16.5)
    assert kwargs["replay"] is camera.request_replay_map_presentation
    assert kwargs["after_cancel"] is core.app.cancel_ui_callback
    assert core.map_runtime is runtime
    assert core.earthforge_publisher is publisher
    runtime.set_theme.assert_called_once_with(ThemeMode.DARK)
    core.close()
    core.close()
    runtime.stop.assert_called_once_with()
    camera.close.assert_called_once_with()
    publisher.close.assert_called_once_with()


@pytest.mark.parametrize(
    "failed",
    [
        "EarthForgeCommandPublisher",
        "MapRendererClient",
        "MapCameraRuntime",
        "NavigationRouteRequestHandler",
        "OrcUiApp",
        "EarthForgeMapRuntime",
        "ShellConnectivityController",
        "StateIngressRuntime",
        "ZeroMqSubscriber",
        "TripRuntime",
        "create_rotary_input",
    ],
)
def test_earthforge_core_rolls_back(factories, failed):
    """! @brief Verify rollback of successfully acquired native owners.
    @param factories Isolated core factories.
    @param failed Acquisition boundary that raises.
    """
    startup = RuntimeError("EarthForge startup")
    factories[failed].side_effect = startup
    publishers = []

    def publisher(*args):
        resource = Mock()
        publishers.append(resource)
        return resource

    factories["ZeroMqPublisher"].side_effect = publisher
    with pytest.raises(RuntimeError) as caught:
        create_core_composition()
    assert caught.value is startup
    factories["MapRuntime"].assert_not_called()
    for name, method in (
        ("EarthForgeCommandPublisher", "close"),
        ("MapCameraRuntime", "close"),
        ("NavigationRouteRequestHandler", "close"),
        ("OrcUiApp", "shutdown"),
        ("EarthForgeMapRuntime", "stop"),
        ("ShellConnectivityController", "close"),
        ("StateIngressRuntime", "close"),
        ("TripRuntime", "close"),
    ):
        factory = factories[name]
        if factory.called and name != failed:
            getattr(factory.return_value, method).assert_called_once_with()
        else:
            getattr(factory.return_value, method).assert_not_called()
    if failed == "TripRuntime":
        factories["ZeroMqSubscriber"].return_value.close.assert_called_once_with()
    for resource in publishers:
        resource.close.assert_called_once_with()
