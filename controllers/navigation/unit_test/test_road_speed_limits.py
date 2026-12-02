# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""GPS freshness, one in-flight lookup, and stale completion retirement."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any
from unittest.mock import Mock

import pytest

from controllers.navigation.road_speed_limit_controller import RoadSpeedLimitController
from ui.navigation.location_sharing_if import LocationSnapshot
from ui.navigation.map_ui_if import GeoPoint
from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitState


TestSetup = tuple[
    RoadSpeedLimitController,
    Mock,
    Mock,
    Mock,
    list[float],
    list[Callable[[], None]],
    list[Callable[[], None]],
]


def setup() -> TestSetup:
    now = [1000.0]
    work: list[Callable[[], None]] = []
    deliveries: list[Callable[[], None]] = []
    provider, ui, dispatcher = Mock(), Mock(), Mock()
    dispatcher.dispatch_ui.side_effect = deliveries.append
    provider.lookup.return_value = RoadSpeedLimitState(20)
    controller = RoadSpeedLimitController(
        provider, ui, dispatcher, work.append, lambda: now[0], lambda: now[0]
    )
    return controller, provider, ui, dispatcher, now, work, deliveries


def snapshot(now: list[float], latitude: float = 0.7) -> LocationSnapshot:
    return LocationSnapshot(GeoPoint(latitude, -1.4), now[0], 5, "gps", False)


def trace(controller: RoadSpeedLimitController, now: list[float]) -> None:
    controller.update_location(snapshot(now))
    now[0] += 0.1
    controller.update_location(snapshot(now, 0.700002))


def test_lookup_is_deferred_and_only_one_is_in_flight() -> None:
    controller, provider, ui, _dispatcher, now, work, deliveries = setup()
    trace(controller, now)
    now[0] += 0.1
    controller.update_location(snapshot(now, 0.700003))
    assert len(work) == 1
    provider.lookup.assert_not_called()
    work.pop()()
    ui.set_road_speed_limit.assert_called_with(RoadSpeedLimitState())
    deliveries.pop()()
    ui.set_road_speed_limit.assert_called_with(RoadSpeedLimitState(20))


@pytest.mark.parametrize("retire", ["close", "weak_gps", "teleport", "cached", "moved"])
def test_old_completion_cannot_restore_limit(retire: str) -> None:
    controller, _provider, ui, _dispatcher, now, work, deliveries = setup()
    trace(controller, now)
    work.pop()()
    now[0] += 0.1
    if retire == "close":
        controller.close()
    elif retire == "weak_gps":
        controller.update_location(replace(snapshot(now), accuracy_m=100))
    elif retire == "cached":
        controller.update_location(replace(snapshot(now), is_cached=True))
    elif retire == "moved":
        controller.update_location(snapshot(now, 0.70002))
    else:
        controller.update_location(snapshot(now, 0.8))
    ui.reset_mock()
    deliveries.pop()()
    states = [call.args[0] for call in ui.set_road_speed_limit.call_args_list]
    assert RoadSpeedLimitState(20) not in states


def test_missing_fixes_expire_sign_and_shutdown_cancels_timer() -> None:
    controller, _provider, ui, dispatcher, now, work, deliveries = setup()
    controller.start()
    trace(controller, now)
    work.pop()()
    deliveries.pop()()
    now[0] += 9
    dispatcher.schedule_ui_callback.call_args.args[1]()
    ui.set_road_speed_limit.assert_called_with(RoadSpeedLimitState())
    controller.close()
    controller.close()
    dispatcher.cancel_ui_callback.assert_called_once()


def test_closed_queue_does_not_call_provider() -> None:
    controller, provider, _ui, _dispatcher, now, work, deliveries = setup()
    trace(controller, now)
    controller.close()
    work.pop()()
    provider.lookup.assert_not_called()
    assert not deliveries


def test_provider_failure_clears_sign_without_propagating_to_ui() -> None:
    controller, provider, ui, _dispatcher, now, work, deliveries = setup()
    provider.lookup.side_effect = RuntimeError("no tiles")
    trace(controller, now)
    work.pop()()
    deliveries.pop()()
    ui.set_road_speed_limit.assert_called_with(RoadSpeedLimitState())


@pytest.mark.parametrize(
    "changes",
    [
        {"is_cached": True},
        {"accuracy_m": None},
        {"accuracy_m": 26},
        {"point": None},
        {"sampled_at_s": 980},
        {"sampled_at_s": 1020},
        {"sampled_at_s": None},
        {"sampled_at_s": float("nan")},
    ],
)
def test_unusable_gps_never_starts_lookup(changes: dict[str, Any]) -> None:
    controller, provider, ui, _dispatcher, now, work, _deliveries = setup()
    controller.update_location(replace(snapshot(now), **changes))
    assert not work
    provider.lookup.assert_not_called()
    ui.set_road_speed_limit.assert_called_with(RoadSpeedLimitState())


def test_delayed_result_cannot_restore_expired_gps() -> None:
    controller, _provider, ui, _dispatcher, now, work, deliveries = setup()
    trace(controller, now)
    work.pop()()
    now[0] += 9
    deliveries.pop()()
    ui.set_road_speed_limit.assert_called_with(RoadSpeedLimitState())


def test_duplicate_or_out_of_order_sample_does_not_extend_gps_freshness() -> None:
    controller, _provider, ui, dispatcher, now, work, deliveries = setup()
    controller.start()
    trace(controller, now)
    old = snapshot(now)
    work.pop()()
    deliveries.pop()()
    now[0] += 9
    controller.update_location(old)
    dispatcher.schedule_ui_callback.call_args.args[1]()
    ui.set_road_speed_limit.assert_called_with(RoadSpeedLimitState())
    assert not work


def test_submit_failure_does_not_leave_controller_stuck() -> None:
    controller, _provider, ui, _dispatcher, now, _work, _deliveries = setup()
    controller._run_work = Mock(side_effect=RuntimeError("executor closed"))
    trace(controller, now)
    ui.set_road_speed_limit.assert_called_with(RoadSpeedLimitState())
    controller.close()


def test_lookups_are_throttled_after_completion() -> None:
    controller, provider, _ui, _dispatcher, now, work, deliveries = setup()
    trace(controller, now)
    work.pop()()
    deliveries.pop()()
    now[0] += 0.5
    controller.update_location(snapshot(now, 0.700003))
    assert not work
    now[0] += 2
    controller.update_location(snapshot(now, 0.700004))
    assert len(work) == 1
    assert provider.lookup.call_count == 1
