# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Own scrcpy virtual-display viewers for native apps on Termux X11."""

import logging
import os
import re
import shlex
import subprocess
import tempfile
from pathlib import Path
from threading import Event, Lock, Thread
from uuid import uuid4

from common.logging.structured import event


class ScrcpyAppPlayer:
    """! @brief Own a scrcpy process and its virtual-display session for one native Android app."""

    window_class = None

    def __init__(self, *, package, app_name="Business app", retain_session=False):
        """! @brief Validate the package and initialize viewer state guarded by the process lock.
        @param self Instance of ScrcpyAppPlayer.
        @param package Android package identifier to start in the virtual display.
        @param app_name Human-readable name used in the unique X11 window title.
        @param retain_session Whether future play requests can reuse a running session.
        @exception ValueError The package does not have a valid dotted Android identifier.
        """
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*)+", package):
            raise ValueError("Invalid Android package")
        self._package = package
        self._window_prefix = f"OpenRoadCode {app_name} Android"
        self._process = None
        self._process_lock = Lock()
        self._pending_destination = None
        self._destination_cancel = Event()
        self._retain_session = retain_session
        self._log_path = None
        self._log_offset = 0
        self._gesture_frame = self._gesture_display = None
        self.window_name = f"{self._window_prefix} {uuid4().hex}"

    def prepare_package(self, package):
        """! @brief Bind the next viewer on the UI thread before its screen is shown.
        @param self Instance of ScrcpyAppPlayer.
        @param package Android package to start on the next launch.
        @exception ValueError The package is invalid or would change apps on a retained session.
        """
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*)+", package):
            raise ValueError("Invalid Android package")
        with self._process_lock:
            if self._retain_session and package != self._package:
                raise ValueError("A retained navigation display cannot change apps")
            self._package = package

    def vertical_crop(self):
        """! @brief Report that no desktop chrome needs cropping from the scrcpy surface.
        @param self Instance of ScrcpyAppPlayer.
        """
        return (0, 0)

    def request_theme_refresh(self):
        """! @brief Android owns its theme. Leave an active route running.
        @param self Instance of ScrcpyAppPlayer.
        """

    def prepare_destination(self, uri):
        """! @brief Queue a deep link for the next owned virtual display, never the phone display.
        @param self Instance of ScrcpyAppPlayer.
        @param uri Waze deep link, or None to clear the pending link.
        @exception ValueError A non-Waze app was configured and a nonempty link supplied.
        """
        with self._process_lock:
            if uri is not None and self._package != "com.waze":
                raise ValueError("Business app destination links are not configured")
            self._pending_destination = uri

    def gesture_surface(self):
        """! @brief Snapshot the live process, window title, frame size, and X11 display under the
            process lock.
        @param self Instance of ScrcpyAppPlayer.
        """
        with self._process_lock:
            if (
                self._process is None
                or self._process.poll() is not None
                or self._gesture_frame is None
            ):
                return None
            return self._process, self.window_name, self._gesture_frame, self._gesture_display

    def play(self, target, *, display, window_position=None, window_size=None):
        """! @brief Start a scrcpy virtual display or reuse the retained viewer and schedule
            pending navigation.
        @param self Instance of ScrcpyAppPlayer.
        @param target Generic media-player field ignored by the Android adapter.
        @param display X11 display receiving the borderless scrcpy viewer.
        @param window_position Generic placement field. The X11 embedder owns positioning.
        @param window_size Host viewport width and height in pixels, defaulting to 1280 by 720.
        @exception ValueError The configured scrcpy renderer is unsupported.
        """
        del target, window_position
        with self._process_lock:
            process = self._process
            if self._retain_session and process is not None and process.poll() is None:
                uri, self._pending_destination = self._pending_destination, None
                if uri is not None:
                    self._destination_cancel.set()
                    cancelled = self._destination_cancel = Event()
                    Thread(
                        target=self._deliver_destination,
                        args=(process, cancelled, uri, self._log_path, self._log_offset),
                        daemon=True,
                    ).start()
                return True
        self.stop()
        # An old viewer may still be tearing down while a new one starts.
        # Never let X11 discovery select that retired process's window.
        self.window_name = f"{self._window_prefix} {uuid4().hex}"
        width, height = window_size or (1280, 720)
        # Match the host aspect ratio instead of letterboxing a fixed 16:9
        # display. Keep enough Android pixels for legible app layouts and use
        # even dimensions for the video encoder.
        width, height = max(1, int(width)), max(1, int(height))
        scale = max(1280 / width, 720 / height)
        display_width = max(2, round(width * scale / 2) * 2)
        display_height = max(2, round(height * scale / 2) * 2)
        renderer = os.environ.get("ORC_SCRCPY_RENDERER", "opengl")
        if renderer not in ("opengl", "opengles2", "software"):
            raise ValueError("ORC_SCRCPY_RENDERER must be opengl, opengles2 or software")
        command = [
            "scrcpy",
            f"--new-display={display_width}x{display_height}/240",
            f"--start-app={self._package}",
            "--no-audio",
            "--window-borderless",
            f"--window-title={self.window_name}",
            f"--render-driver={renderer}",
            f"--window-width={width}",
            f"--window-height={height}",
        ]
        # SDL may reapply its startup position after X11 reparenting. Desktop
        # coordinates would then become an offset inside ORC and clip the view.
        # The embedder owns placement; the viewer starts at the same local origin.
        command.extend(("--window-x=0", "--window-y=0"))
        environment = dict(
            os.environ, DISPLAY=display, SDL_VIDEODRIVER="x11", SDL_MOUSE_AUTO_CAPTURE="0"
        )
        log_name = "orc-scrcpy-waze.log" if self._package == "com.waze" else "orc-scrcpy-app.log"
        log_path = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()) / log_name
        with log_path.open("ab") as log:
            log_offset = log.tell()
            process = subprocess.Popen(
                command, env=environment, stdout=log, stderr=subprocess.STDOUT
            )
        with self._process_lock:
            self._process = process
            self._gesture_frame = (display_width, display_height)
            self._gesture_display = display
            self._log_path, self._log_offset = log_path, log_offset
            uri, self._pending_destination = self._pending_destination, None
            cancelled = self._destination_cancel = Event()
        if uri is not None:
            Thread(
                target=self._deliver_destination,
                args=(process, cancelled, uri, log_path, log_offset),
                daemon=True,
            ).start()
        return True

    def stop(self):
        """! @brief Cancel destination delivery and signal termination before scheduling process
            reaping.
        @param self Instance of ScrcpyAppPlayer.
        """
        self._destination_cancel.set()
        with self._process_lock:
            process, self._process = self._process, None
        if process is None or process.poll() is not None:
            return
        try:
            process.terminate()
        except ProcessLookupError:
            pass
        # Signal synchronously so application shutdown cannot strand the viewer;
        # only the potentially slow wait/kill/reap belongs on the worker.
        Thread(target=self._stop_process, args=(process,), daemon=True).start()

    @staticmethod
    def _deliver_destination(process, cancelled, uri, log_path, log_offset):
        logger = logging.getLogger("navigation.waze")
        try:
            for _ in range(200):
                if cancelled.wait(0.1):
                    return
                if process.poll() is not None:
                    break
                with log_path.open("rb") as stream:
                    stream.seek(log_offset)
                    match = re.search(rb"New display:[^\r\n]*\(id=(\d+)\)", stream.read(262144))
                if match is None:
                    continue
                display_id = int(match[1])
                if display_id <= 0 or cancelled.is_set():
                    return
                # adb shell joins arguments again; quote the URI's ampersand for
                # the remote shell as well as avoiding a host shell entirely.
                command = shlex.join(
                    [
                        "am",
                        "start",
                        "--display",
                        str(display_id),
                        "-a",
                        "android.intent.action.VIEW",
                        "-d",
                        uri,
                        "-p",
                        "com.waze",
                    ]
                )
                result = subprocess.run(
                    ["adb", "shell", command],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
                if result.returncode or any(
                    word in result.stdout + result.stderr
                    for word in ("Error:", "Exception", "unable to resolve")
                ):
                    break
                event(
                    logger,
                    logging.INFO,
                    "destination.sent",
                    "Waze destination sent to the virtual display",
                )
                return
        except (OSError, subprocess.SubprocessError):
            pass
        event(
            logger,
            logging.WARNING,
            "destination.failed",
            "Could not deliver the Waze destination to the virtual display; retry from ORC",
        )

    @staticmethod
    def _stop_process(process):
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)


class ScrcpyWazePlayer(ScrcpyAppPlayer):
    """! @brief Keep Waze's retained route viewer separate from temporary business apps."""

    def __init__(self, *, retain_session=False):
        """! @brief Bind the player to the Waze package and viewer title.
        @param self Instance of ScrcpyWazePlayer.
        @param retain_session Whether to keep the Waze viewer across repeated requests.
        """
        super().__init__(package="com.waze", app_name="Waze", retain_session=retain_session)
