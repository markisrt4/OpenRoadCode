# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief OpenRoadCode automotive UI composition entry point."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
import time
from collections.abc import Callable
from typing import TextIO

from apps.orcUi.display_connection import DisplayUnavailableError
from apps.orcUi.runtime_features import RuntimeFeatures, add_runtime_arguments
from common.logging.structured import configure_logging, event
from common.logging.viewer import follow

__all__ = ["main"]


class StartupReporter:
    """! @brief Render immediate terminal milestones and retain their structured timings."""

    _LEADER_COLUMN = 64

    def __init__(
        self,
        logger: logging.Logger,
        *,
        started_at: float,
        output: TextIO | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """! @brief Initialize monotonic startup timing and diagnostic output.
        @param self Instance of StartupReporter.
        @param logger Startup diagnostic logger receiving structured progress events.
        @param started_at Monotonic timestamp in seconds of the original startup.
        @param output Callback that emits human-readable startup progress.
        @param clock Clock callable used for sampling or timing the operation.
        """
        self._logger = logger
        self._started_at = started_at
        self._previous_at = started_at
        self._output = output or sys.stderr
        self._clock = clock

    def __call__(self, stage: str, message: str) -> None:
        """! @brief Invoke the configured callback or factory.
        @param self Instance of StartupReporter.
        @param stage Name of the startup stage being timed.
        @param message Human-readable message shown or logged by the caller.
        """
        now = self._clock()
        duration = max(0.0, now - self._previous_at)
        elapsed = max(0.0, now - self._started_at)
        self._previous_at = now
        label = f"[{elapsed:9.3f}] {message} "
        leader = "." * max(3, self._LEADER_COLUMN - len(label))
        suffix = f"(+{duration:.3f}s)"
        print(f"{label}{leader} {suffix}", file=self._output, flush=True)
        event(
            self._logger,
            logging.INFO,
            "app.startup.progress",
            message,
            stage=stage,
            duration_ms=round(duration * 1000),
            elapsed_ms=round(elapsed * 1000),
        )


def main(
    *,
    startup_started_at: float | None = None,
    on_ui_ready: Callable[[], None] | None = None,
) -> None:
    """! @brief Resolve startup options and run the composed OpenRoadCode UI.
    @param startup_started_at Optional original monotonic startup timestamp in seconds.
    @param on_ui_ready Optional callback invoked when Tk is ready.
    @exception SystemExit The CLI exits after an argument error or the requested diagnostic probe.
    """
    parser = argparse.ArgumentParser(
        description=__doc__.removeprefix("! @brief ") if __doc__ else None
    )
    parser.add_argument("--follow-logs", action="store_true")
    parser.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
    parser.add_argument("--log-component", help="Live viewer component prefix")
    parser.add_argument(
        "--splash",
        action=argparse.BooleanOptionalAction,
        help="Show the startup splash (default on desktop Linux and Raspberry Pi)",
    )
    parser.add_argument(
        "--check-ecu-gl", action="store_true", help="Check the ECU OpenGL renderer and exit"
    )
    add_runtime_arguments(parser)
    args = parser.parse_args()
    features = RuntimeFeatures.resolve(args, os.environ)
    features.apply(os.environ)
    if args.check_ecu_gl and os.environ.get("ORC_NO_OPENGL") == "1":
        parser.error("--check-ecu-gl requires OpenGL")
    if args.check_ecu_gl:
        from apps.orcUi.frontend.tk.ecu_gl_diagnostics import main as check_ecu_gl

        raise SystemExit(check_ecu_gl())
    if args.log_level:
        os.environ["ORC_LOG_LEVEL"] = args.log_level
    store = configure_logging(level=args.log_level, stderr=False, store_level="DEBUG")
    logger = logging.getLogger("orc.lifecycle")
    report_startup = StartupReporter(
        logger,
        started_at=startup_started_at or time.monotonic(),
    )
    report_startup("application_modules", "Application modules loaded")

    stop = threading.Event()
    viewer = None
    if args.follow_logs:
        snapshot = store.path.stat() if store.path.exists() else None
        start_offset = (snapshot.st_ino, snapshot.st_size) if snapshot else None
        viewer = threading.Thread(
            target=follow,
            kwargs={
                "path": store.path,
                "stop": stop,
                "component": args.log_component,
                "level": args.log_level or os.environ.get("ORC_LOG_LEVEL", "INFO"),
                "compact": (args.log_level or os.environ.get("ORC_LOG_LEVEL", "INFO")) != "DEBUG",
                "start_offset": start_offset,
                "exclude_events": ("app.startup.progress",),
            },
            daemon=True,
        )
        viewer.start()
    event(logger, logging.INFO, "app.started", "ORC UI starting")
    try:
        from apps.orcUi.composition.application import create_orc_ui_composition

        report_startup("composition_import", "Subsystem composition loaded")
        create_orc_ui_composition(progress=report_startup).run(on_ui_ready=on_ui_ready)
    except DisplayUnavailableError as error:
        event(
            logger,
            logging.ERROR,
            "app.display_unavailable",
            str(error),
        )
        raise
    except Exception:
        logger.exception("ORC UI failed", extra={"event": "app.failed"})
        raise
    finally:
        event(logger, logging.INFO, "app.stopped", "ORC UI stopped")
        stop.set()
        if viewer:
            viewer.join(timeout=2)


if __name__ == "__main__":
    main()
