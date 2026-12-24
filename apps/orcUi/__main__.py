# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Module entry point for ``python -m apps.orcUi``."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import time
from importlib import import_module

from apps.orcUi.display_connection import DisplayUnavailableError
from apps.orcUi.startup_splash import StartupSplashProcess, splash_requested
from scripts.runtime_dependencies import require_dependencies


def _require_display() -> None:
    """Verify that the configured graphical display is reachable."""
    display = os.environ.get("DISPLAY")

    if not display:
        print(
            "[ERROR] OpenRoadCode UI cannot start: DISPLAY is not set.",
            file=sys.stderr,
        )
    else:
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import tkinter; root = tkinter.Tk(); root.destroy()",
                ],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if result.returncode == 0:
                return
            print(
                f"[ERROR] Cannot initialize Tk on display {display}.",
                file=sys.stderr,
            )
            if result.stderr:
                print(
                    result.stderr.strip().splitlines()[-1],
                    file=sys.stderr,
                )
        except (OSError, subprocess.TimeoutExpired) as error:
            print(
                f"[ERROR] Display connectivity check failed: {error}",
                file=sys.stderr,
            )

    if os.environ.get("TERMUX_VERSION") or "com.termux" in os.environ.get("PREFIX", ""):
        print(
            "[INFO] Start Termux:X11 and verify DISPLAY=:1.",
            file=sys.stderr,
        )
    else:
        print(
            "[INFO] Verify that the graphical session is running and DISPLAY is correct.",
            file=sys.stderr,
        )

    print("[INFO] ORC UI startup cancelled.", file=sys.stderr)
    raise SystemExit(2)


def _require_musicforge() -> None:
    """Check the required analysis API before application composition imports."""
    try:
        analysis = import_module("musicforge.analysis")
        for name in (
            "MusicAnalyzer",
            "MusicAnalyzerIf",
            "MusicAnalysisState",
            "PercussionActivity",
        ):
            getattr(analysis, name)
    except (ImportError, AttributeError, OSError) as error:
        interpreter = shlex.quote(sys.executable)
        print(
            "OpenRoadCode UI cannot start: libMusicForge audio analysis is unavailable.\n"
            f"Python: {sys.executable}\n"
            f"Import problem: {error}\n\n"
            "Install or repair it in this Python environment from the repository root:\n"
            f"    PYTHON={interpreter} bash scripts/installers/install_libmusicforge.sh\n\n"
            "Then run ./runOrcUi again.",
            file=sys.stderr,
        )
        raise SystemExit(2) from None


def _main() -> None:
    help_requested = any(option in sys.argv[1:] for option in ("-h", "--help"))
    if not help_requested:
        require_dependencies()
        _require_display()
    check_only = help_requested or "--check-ecu-gl" in sys.argv[1:]
    splash = None
    startup_started_at = time.monotonic()
    if not check_only and splash_requested(sys.argv[1:], os.environ):
        splash = StartupSplashProcess.start()
    print(
        "[    0.000] Startup initiated",
        file=sys.stderr,
        flush=True,
    )
    try:
        if not check_only:
            _require_musicforge()
        from apps.orcUi.main import main

        main(
            startup_started_at=startup_started_at,
            on_ui_ready=splash.finish if splash is not None else None,
        )
    except DisplayUnavailableError as error:
        print(
            f"[ERROR] Graphical display unavailable: {error}",
            file=sys.stderr,
        )
        print(
            "[INFO] Restore the graphical session and restart OpenRoadCode.",
            file=sys.stderr,
        )
        print("[INFO] ORC UI startup cancelled.", file=sys.stderr)
        raise SystemExit(2) from None
    except SystemExit as error:
        if splash is not None and error.code not in (None, 0):
            splash.finish(
                "OpenRoadCode could not finish startup. See the launcher output for details."
            )
        raise
    except Exception as error:
        if splash is not None:
            splash.finish(str(error) or type(error).__name__)
        raise
    finally:
        if splash is not None:
            splash.finish()


if __name__ == "__main__":
    _main()
