# SPDX-License-Identifier: MIT
"""! @brief Start the optional splash without moving ORC's Tk work off its main thread."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Mapping, Sequence
from threading import Thread


def splash_requested(arguments: Sequence[str], environment: Mapping[str, str]) -> bool:
    """! @brief Resolve an explicit splash flag or the desktop default before importing Tk.
    @param arguments Raw command-line arguments used to resolve explicit splash switches.
    @param environment Process environment mapping used for runtime feature policy.
    @return Whether startup should display the splash.
    """
    for argument in reversed(arguments):
        if argument in {"--splash", "--no-splash"}:
            return argument == "--splash"
    return (
        sys.platform == "linux"
        and not environment.get("TERMUX_VERSION")
        and not environment.get("PREFIX", "").startswith("/data/data/com.termux/")
    )


class StartupSplashProcess:
    """! @brief Own the child process displaying progress before Tk starts."""

    def __init__(self, process: subprocess.Popen[str]) -> None:
        """! @brief Take ownership of the spawned startup splash process.
        @param self Instance of StartupSplashProcess.
        @param process Spawned process with a writable progress stream.
        """
        self._process = process

    @classmethod
    def start(cls) -> StartupSplashProcess | None:
        """! @brief Launch the startup splash process with a progress input stream.
        @param cls Class receiving the call.
        @return Owned splash process, or None when spawning the splash fails.
        """
        try:
            process = subprocess.Popen(
                [sys.executable, "-m", "frontends.tk.system.orc_startup_splash"],
                stdin=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except OSError as error:
            print(f"Could not start the ORC splash: {error}", file=sys.stderr)
            return None
        Thread(target=process.wait, name="orc-splash-reaper", daemon=True).start()
        return cls(process)

    def finish(self, failure: str | None = None) -> None:
        """! @brief Close the splash, or leave a short-lived failure message visible.
        @param self Instance of StartupSplashProcess.
        @param failure Optional startup failure text to show before the splash exits.
        """
        pipe = self._process.stdin
        if pipe is None or pipe.closed:
            return
        try:
            with pipe:
                if failure:
                    pipe.write(failure[:750].replace("\n", " ") + "\n")
        except OSError:
            # The splash may already have closed or been unavailable.
            pass
