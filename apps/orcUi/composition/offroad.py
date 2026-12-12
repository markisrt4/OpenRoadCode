# SPDX-License-Identifier: MIT

"""! @brief Wire the integrated Off Road dashboard to the navigation service."""

import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from apps.orcUi.frontend.tk.offroad_screen import OffRoadScreen
from apps.orcUi.frontend.tk.presentation_state import OrcUiPresentationState
from common.resource_cleanup import ResourceCleanup, close_resources
from config.service_runtime_config import ServiceRuntimeConfigParser
from controllers.navigation.offroad_command_controller import OffroadCommandController
from frontends.tk.tk_screen_host_if import TkScreenHostIf
from services.navigation.navigation_command_client import NavigationCommandClient
from services.navigation.navigation_service_cli import DEFAULT_RUNTIME_CONFIG
from ui.system import StatusMessage
from ui.theme import ThemeBundle


def configure_offroad(
    host: TkScreenHostIf,
    *,
    theme_bundle: Callable[[], ThemeBundle],
    presentation: OrcUiPresentationState,
    on_back: Callable[[], None],
) -> tuple[OffRoadScreen, Callable[[], None]]:
    """! @brief Compose the dashboard and own its background command worker.
    @param host Shell used to mount the dashboard and dispatch UI work.
    @param theme_bundle Factory for the current theme.
    @param presentation Retained navigation telemetry.
    @param on_back Callback for returning to the previous screen.
    @return The dashboard and its command-resource cleanup callback.
    """
    config_path = os.environ.get("OPENROADCODE_RUNTIME_CONFIG") or DEFAULT_RUNTIME_CONFIG
    navigation = ServiceRuntimeConfigParser(config_path).load().navigation
    with ResourceCleanup() as cleanup:
        workers = ThreadPoolExecutor(max_workers=1, thread_name_prefix="offroad-command")

        def stop_workers() -> None:
            workers.shutdown(wait=False, cancel_futures=True)

        cleanup.callback(stop_workers)

        def run_work(callback: Callable[[], None]) -> None:
            workers.submit(callback)

        def show_status(status: StatusMessage) -> None:
            screen.apply_command_status(status)

        controller = OffroadCommandController(
            NavigationCommandClient(navigation.command_endpoint, timeout_ms=15000),
            host,
            run_work,
            show_status,
        )
        cleanup.callback(controller.close)
        screen = OffRoadScreen(
            host,
            theme_bundle=theme_bundle,
            presentation=presentation,
            on_back=on_back,
            request_handler=controller,
        )

        def close() -> None:
            close_resources(controller.close, stop_workers)

        cleanup.release()
        return screen, close
