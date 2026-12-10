# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Recover missed nested-Weston output resizes without blocking the UI."""

import os
import subprocess
from threading import Event, RLock, Thread

from apps.orcUi.adapters.waydroid_surface_player import WINDOW_CLASS, find_managed_window
from frontends.x11.x11_window_embedder import X11WindowEmbedder


class WaydroidWindowEmbedder(X11WindowEmbedder):
    """! @brief Verify Android's output, since an X11 resize alone is not an acknowledgement."""

    def __init__(self):
        """! @brief Initialize synchronization and cancellation for deferred output resizes.
        @param self Instance of WaydroidWindowEmbedder.
        """
        super().__init__()
        self._resize_lock = RLock()
        self._resize_cancel = Event()

    @staticmethod
    def _find_by_class(window_class: str) -> int | None:
        if window_class == WINDOW_CLASS:
            return find_managed_window(dict(os.environ))
        return X11WindowEmbedder._find_by_class(window_class)

    def resize(self, width, height):
        """! @brief Resize the X11 child immediately and schedule output verification for the
            latest size.
        @param self Instance of WaydroidWindowEmbedder.
        @param width Requested viewport width in pixels.
        @param height Requested viewport height in pixels, before vertical cropping.
        """
        with self._resize_lock:
            self._resize_cancel.set()
            cancelled = self._resize_cancel = Event()
            super().resize(width, height)
            if self.window_id is None:
                return
            target = (max(1, int(width)), max(1, int(height)))
            crop = self._vertical_crop
            Thread(target=self._settle, args=(cancelled, target, crop), daemon=True).start()

    @staticmethod
    def _android_size():
        try:
            dimensions = []
            for name in ("waydroid.display_width", "waydroid.display_height"):
                result = subprocess.run(
                    ["waydroid", "prop", "get", name],
                    capture_output=True,
                    text=True,
                    timeout=2,
                    check=True,
                )
                dimensions.append(int(result.stdout.strip()))
            return tuple(dimensions)
        except (OSError, subprocess.SubprocessError, ValueError):
            return None

    def _settle(self, cancelled, target, crop):
        expected = (target[0], target[1] + sum(crop))
        # Allow normal output configuration to finish before touching geometry.
        for _ in range(3):
            if cancelled.wait(1):
                return
            actual = self._android_size()
            if actual is None or actual == expected:
                return
            with self._resize_lock:
                if cancelled.is_set() or self.window_id is None:
                    return
                # Repeating the same X11 size produces no ConfigureNotify.
                # Keep the intermediate size for a full compositor round trip.
                super().resize(max(1, target[0] - 2), target[1])
            if cancelled.wait(1):
                return
            with self._resize_lock:
                if cancelled.is_set() or self.window_id is None:
                    return
                super().resize(*target)

    def clear(self):
        """! @brief Cancel any pending verification and clear the X11 embedding.
        @param self Instance of WaydroidWindowEmbedder.
        """
        with self._resize_lock:
            self._resize_cancel.set()
            super().clear()

    def detach(self, parent_window_id):
        """! @brief Cancel output verification before returning the borrowed window to its parent.
        @param self Instance of WaydroidWindowEmbedder.
        @param parent_window_id X11 identifier of the parent to restore.
        """
        with self._resize_lock:
            self._resize_cancel.set()
            super().detach(parent_window_id)
