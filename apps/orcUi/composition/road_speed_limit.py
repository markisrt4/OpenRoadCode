# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Own the local road-limit worker and dispatch GPS observations safely."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from common.resource_cleanup import ResourceCleanup, close_resources
from config.service_runtime_config import ServiceRuntimeConfigParser
from controllers.navigation.road_speed_limit_controller import RoadSpeedLimitController
from controllers.navigation.valhalla_speed_limit_provider import ValhallaSpeedLimitProvider
from protocols.valhalla.valhalla_http_client import ValhallaHttpClient
from services.automotive.automotive_service_cli import DEFAULT_RUNTIME_CONFIG
from ui.navigation.location_sharing_if import LocationSnapshot
from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitUiIf
from ui.ui_dispatcher_if import UiDispatcherIf


@dataclass
class RoadSpeedLimitComposition:
    """! @brief Own the controller bound to Home road-speed presentation."""

    controller: RoadSpeedLimitController
    workers: ThreadPoolExecutor

    def close(self) -> None:
        """! @brief Close the road-speed controller and cancel queued worker tasks.
        @param self Instance of RoadSpeedLimitComposition.
        """
        close_resources(
            self.controller.close,
            lambda: self.workers.shutdown(wait=False, cancel_futures=True),
        )


def configure_road_speed_limit(
    dispatcher: UiDispatcherIf,
    home: RoadSpeedLimitUiIf,
    observe_location: Callable[[Callable[[LocationSnapshot], None]], None],
) -> RoadSpeedLimitComposition | None:
    """! @brief Bind retained location to the Home road-speed controller when the feature is
        available.
    @param dispatcher UI dispatcher for delivering work to the Tk thread.
    @param home Home screen or its presentation contract.
    @param observe_location Callback registrar for retained location updates.
    @return Composition owning the controller, or None when unavailable.
    """
    config = ServiceRuntimeConfigParser(DEFAULT_RUNTIME_CONFIG).load().navigation.route_planning
    if not config.enabled or config.backend != "valhalla":
        return None
    with ResourceCleanup() as cleanup:
        workers = ThreadPoolExecutor(max_workers=1, thread_name_prefix="road-speed-limit")
        cleanup.callback(lambda: workers.shutdown(wait=False, cancel_futures=True))

        def run_work(callback: Callable[[], None]) -> None:
            workers.submit(callback)

        controller = RoadSpeedLimitController(
            ValhallaSpeedLimitProvider(ValhallaHttpClient(config.base_url, timeout_seconds=2.0)),
            home,
            dispatcher,
            run_work,
        )
        cleanup.callback(controller.close)

        def position_changed(snapshot: LocationSnapshot) -> None:
            dispatcher.dispatch_ui(lambda: controller.update_location(snapshot))

        observe_location(position_changed)
        controller.start()
        cleanup.release()
        return RoadSpeedLimitComposition(controller, workers)
    return None
