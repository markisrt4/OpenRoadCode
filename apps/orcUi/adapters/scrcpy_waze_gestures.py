# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Deliver gestures to the owned scrcpy X11 window, never a default display."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from ui.navigation.waze_gesture_if import WazeGesture


class ScrcpyWazeGestures:
    """! @brief Send Waze gestures to the embedded scrcpy session only while that session owns the
        X11 window.
    """

    def __init__(self, player, embedder):
        """! @brief Bind the active Android session and its X11 embedding.
        @param self Instance of ScrcpyWazeGestures.
        @param player scrcpy player exposing the current process, window, and viewport.
        @param embedder X11 embedding that supplies the current child window identifier.
        """
        self._player, self._embedder = player, embedder

    @property
    def available(self):
        """! @brief Report whether both a live scrcpy gesture surface and an embedded window exist.
        @param self Instance of ScrcpyWazeGestures.
        """
        return self._embedder.window_id is not None and self._player.gesture_surface() is not None

    def perform(self, gesture, cancelled):
        """! @brief Send a pan or zoom gesture and stop the helper when its window or session
            changes.
        @param self Instance of ScrcpyWazeGestures.
        @param gesture Waze gesture enum value to send to the scrcpy frame.
        @param cancelled Predicate checked before launch and while waiting for the sender.
        @exception ValueError The gesture is outside the Waze gesture enumeration.
        @exception RuntimeError The helper exceeds its deadline or reports failure.
        """
        gesture = WazeGesture(gesture)
        surface, window = self._player.gesture_surface(), self._embedder.window_id
        if surface is None or window is None or cancelled():
            return
        session, title, frame_size, display = surface
        payload = json.dumps(
            dict(window=window, title=title, frame_size=frame_size, gesture=gesture.value)
        )
        process = subprocess.Popen(
            [sys.executable, "-m", "frontends.x11.scrcpy_gesture_sender"],
            cwd=Path(__file__).resolve().parents[3],
            env=dict(os.environ, DISPLAY=display),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            deadline, pending = time.monotonic() + 5, payload
            while True:
                current = self._player.gesture_surface()
                if (
                    cancelled()
                    or current is None
                    or current[0] is not session
                    or self._embedder.window_id != window
                ):
                    return
                if time.monotonic() >= deadline:
                    raise RuntimeError("The Waze gesture sender did not respond")
                try:
                    _, error = process.communicate(input=pending, timeout=0.05)
                    break
                except subprocess.TimeoutExpired:
                    pending = None
            if process.returncode:
                raise RuntimeError("Waze gesture failed: " + error[-500:])
        finally:
            if process.poll() is None:
                process.terminate()  # Sender releases mouse/Ctrl in its finally block.
                try:
                    process.communicate(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate(timeout=1)
