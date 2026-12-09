# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Composition dispatches GPS and closes road-limit work before the UI."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from apps.orcUi.composition.application_resources import OrcUiComposition
from apps.orcUi.composition.road_speed_limit import configure_road_speed_limit
from ui.navigation.location_sharing_if import LocationSnapshot

MODULE = "apps.orcUi.composition.road_speed_limit"


def config(enabled=True):
    """! @brief Create a road-speed policy for the requested enabled state.
    @param enabled Whether the feature begins enabled in this case.
    """
    return SimpleNamespace(
        navigation=SimpleNamespace(
            route_planning=SimpleNamespace(
                enabled=enabled, backend="valhalla", base_url="http://127.0.0.1:8002"
            )
        )
    )


def test_gps_is_marshaled_before_controller_receives_it_and_cleanup_is_ordered():
    """! @brief Verify that GPS is marshaled before controller receives it and cleanup is ordered."""
    dispatcher, home, observe = Mock(), Mock(), Mock()
    with (
        patch(f"{MODULE}.ServiceRuntimeConfigParser") as parser,
        patch(f"{MODULE}.ThreadPoolExecutor") as executor,
        patch(f"{MODULE}.RoadSpeedLimitController") as controller,
    ):
        parser.return_value.load.return_value = config()
        resource = configure_road_speed_limit(dispatcher, home, observe)
        assert resource is not None
        snapshot = LocationSnapshot()
        observe.call_args.args[0](snapshot)
        controller.return_value.update_location.assert_not_called()
        dispatcher.dispatch_ui.call_args.args[0]()
        controller.return_value.update_location.assert_called_once_with(snapshot)

        order = []
        controller.return_value.close.side_effect = lambda: order.append("controller")
        executor.return_value.shutdown.side_effect = lambda **_kwargs: order.append("worker")
        resource.close()
        assert order == ["controller", "worker"]


def test_disabled_routing_does_not_create_worker_or_subscribe():
    """! @brief Verify that disabled routing does not create worker or subscribe."""
    observe = Mock()
    with (
        patch(f"{MODULE}.ServiceRuntimeConfigParser") as parser,
        patch(f"{MODULE}.ThreadPoolExecutor") as executor,
    ):
        parser.return_value.load.return_value = config(enabled=False)
        assert configure_road_speed_limit(Mock(), Mock(), observe) is None
        executor.assert_not_called()
        observe.assert_not_called()


def test_failed_subscription_releases_acquired_resources():
    """! @brief Verify that failed subscription releases acquired resources."""
    with (
        patch(f"{MODULE}.ServiceRuntimeConfigParser") as parser,
        patch(f"{MODULE}.ThreadPoolExecutor") as executor,
        patch(f"{MODULE}.RoadSpeedLimitController") as controller,
    ):
        parser.return_value.load.return_value = config()
        with pytest.raises(RuntimeError, match="subscription failed"):
            configure_road_speed_limit(
                Mock(), Mock(), Mock(side_effect=RuntimeError("subscription failed"))
            )
        controller.return_value.close.assert_called_once()
        executor.return_value.shutdown.assert_called_once_with(wait=False, cancel_futures=True)


def test_application_retires_speed_limit_before_ui_shutdown():
    """! @brief Verify that application retires speed limit before UI shutdown."""
    order = []
    core, resource = Mock(), Mock()
    core.app.shutdown.side_effect = lambda: order.append("app")
    resource.close.side_effect = lambda: order.append("limit")
    composition = OrcUiComposition(
        core=core,
        runtime=Mock(),
        radio=Mock(),
        media=Mock(),
        games=Mock(),
        weather=Mock(),
        road_speed_limit=resource,
    )

    composition.close()

    assert order == ["limit", "app"]
