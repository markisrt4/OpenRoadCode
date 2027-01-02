"""Embed an X11 application window inside an existing X11 host window."""

from __future__ import annotations

import ctypes
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from ctypes.util import find_library

from .window_embedder_if import WindowEmbedderIf


class X11WindowEmbedder(WindowEmbedderIf):
    """Use xdotool to reparent an application window into an ORC frontend host."""

    def __init__(self, timeout_seconds: float = 8.0) -> None:
        self._timeout_seconds = timeout_seconds
        self._window_id: int | None = None
        self._host_window_id: int | None = None
        self._relax_size_hints = False
        self._vertical_crop = (0, 0)
        self._concealed = False

    @staticmethod
    def supported() -> bool:
        return shutil.which("xdotool") is not None

    @property
    def window_id(self) -> int | None:
        return self._window_id

    @staticmethod
    def root_window_id() -> int:
        """Resolve the X11 root without relying on a nonexistent Tk winfo API."""
        try:
            result = subprocess.run(
                ["xwininfo", "-root"], capture_output=True, text=True, check=True, timeout=3
            )
        except FileNotFoundError:
            return X11WindowEmbedder._root_from_xlib()
        except (OSError, subprocess.SubprocessError) as error:
            raise RuntimeError(
                "Could not read the X11 root window; check DISPLAY and X11 access"
            ) from error
        match = re.search(r"Window id:\s*(0x[0-9a-fA-F]+)", result.stdout)
        if match is None:
            raise RuntimeError("Could not identify the X11 root window")
        return int(match.group(1), 16)

    @staticmethod
    def _root_from_xlib() -> int:
        """Termux may lack xwininfo; reuse Tk's existing system X11 library."""
        try:
            library = ctypes.CDLL(find_library("X11") or "libX11.so")
            library.XOpenDisplay.argtypes = [ctypes.c_char_p]
            library.XOpenDisplay.restype = ctypes.c_void_p
            library.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            library.XDefaultRootWindow.restype = ctypes.c_ulong
            library.XCloseDisplay.argtypes = [ctypes.c_void_p]
            library.XCloseDisplay.restype = ctypes.c_int
            display = library.XOpenDisplay(None)
            if not display:
                raise RuntimeError("Could not open the X11 display; check DISPLAY and X11 access")
            try:
                root = int(library.XDefaultRootWindow(display))
                if root == 0:
                    raise RuntimeError("Could not identify the X11 root window")
                return root
            finally:
                library.XCloseDisplay(display)
        except (OSError, AttributeError) as error:
            raise RuntimeError(
                "Could not load the X11 library needed to preserve the viewer window"
            ) from error

    def embed(
        self,
        process_id: int,
        host_window_id: int,
        width: int,
        height: int,
        *,
        window_name: str | None = None,
        window_class: str | None = None,
        relax_size_hints: bool = False,
        cancelled: Callable[[], bool] | None = None,
        failure_parent_window_id: int | None = None,
        vertical_crop: tuple[int, int] = (0, 0),
        concealed: bool = False,
    ) -> int:
        """Find, hide, reparent, size, and map an X11 client inside the host."""
        if not self.supported():
            raise RuntimeError("xdotool is required for embedded X11 windows")

        deadline = time.monotonic() + self._timeout_seconds
        last_error: subprocess.SubprocessError | None = None
        while time.monotonic() < deadline:
            if cancelled is not None and cancelled():
                raise RuntimeError("Native embedding was cancelled")
            window_id = self._find_by_process(process_id)
            if window_id is None and window_class:
                window_id = self._find_by_class(window_class)
            if window_id is None and window_name:
                window_id = self._find_by_name(window_name)
            if window_id is None:
                time.sleep(0.05)
                continue
            try:
                subprocess.run(
                    ["xdotool", "windowunmap", str(window_id)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                subprocess.run(
                    ["xdotool", "windowreparent", str(window_id), str(host_window_id)],
                    check=True,
                    capture_output=True,
                    text=True,
                )

                self._window_id = window_id
                self._host_window_id = host_window_id
                self._relax_size_hints = relax_size_hints
                self._concealed = concealed
                self.set_vertical_crop(*vertical_crop)
                self.resize(width, height)
                if self._window_id is None:
                    raise subprocess.SubprocessError("X11 client disappeared during embedding")
                subprocess.run(
                    ["xdotool", "windowmap", str(window_id)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                subprocess.run(
                    ["xdotool", "sync", str(window_id)],
                    check=False,
                    capture_output=True,
                )
                time.sleep(0.05)
                self.resize(width, height)
                if self._window_id is None:
                    raise subprocess.SubprocessError("X11 client disappeared during embedding")
                return window_id
            except subprocess.SubprocessError as error:
                last_error = error
                if failure_parent_window_id is not None:
                    # Preserve a borrowed compositor even after a late resize
                    # failure: it must not remain under a soon-destroyed host.
                    subprocess.run(
                        [
                            "xdotool",
                            "windowreparent",
                            str(window_id),
                            str(failure_parent_window_id),
                        ],
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                self._window_id = None
                self._host_window_id = None
                self._relax_size_hints = False
                subprocess.run(
                    ["xdotool", "windowmap", str(window_id)],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                time.sleep(0.15)

        selectors = []
        if process_id > 0:
            selectors.append(f"process {process_id}")
        if window_class:
            selectors.append(f"window class {window_class!r}")
        if window_name:
            selectors.append(f"window name {window_name!r}")
        target = " or ".join(selectors) or "requested application"
        detail = f"; last X11 error: {last_error}" if last_error else ""
        raise RuntimeError(f"no usable X11 window found for {target}{detail}")

    def hide(
        self,
        process_id: int,
        *,
        window_name: str | None = None,
        window_class: str | None = None,
    ) -> int:
        """Find and unmap a matching X11 window without claiming it as embedded."""
        if not self.supported():
            raise RuntimeError("xdotool is required for embedded X11 windows")

        deadline = time.monotonic() + self._timeout_seconds
        while time.monotonic() < deadline:
            window_id = self._find_by_process(process_id)
            if window_id is None and window_class:
                window_id = self._find_by_class(window_class)
            if window_id is None and window_name:
                window_id = self._find_by_name(window_name)
            if window_id is None:
                time.sleep(0.05)
                continue

            result = subprocess.run(
                ["xdotool", "windowunmap", str(window_id)],
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                return window_id
            time.sleep(0.05)

        raise RuntimeError("no usable X11 window found to hide")

    def detach(self, parent_window_id: int) -> None:
        window_id = self._window_id
        self.clear()
        if window_id is None:
            return
        exists = subprocess.run(
            ["xdotool", "getwindowgeometry", "--shell", str(window_id)],
            check=False,
            capture_output=True,
            text=True,
        )
        if exists.returncode != 0:
            return
        # Reparenting a *mapped* client to the desktop requests that the window
        # manager manage/map it. Unmap first so a late WM map cannot undo hide.
        hidden = subprocess.run(
            ["xdotool", "windowunmap", str(window_id)],
            check=False,
            capture_output=True,
            text=True,
        )
        if hidden.returncode != 0:
            return
        reparent = subprocess.run(
            ["xdotool", "windowreparent", str(window_id), str(parent_window_id)],
            check=False,
            capture_output=True,
            text=True,
        )
        if reparent.returncode == 0:
            subprocess.run(
                ["xdotool", "windowunmap", str(window_id)],
                check=False,
                capture_output=True,
                text=True,
            )

    @staticmethod
    def _find_by_process(process_id: int) -> int | None:
        if process_id <= 0:
            return None
        result = subprocess.run(
            ["xdotool", "search", "--pid", str(process_id)],
            capture_output=True,
            text=True,
            check=False,
        )
        return X11WindowEmbedder._best_window_id(result)

    @staticmethod
    def _find_by_class(window_class: str) -> int | None:
        escaped = re.escape(window_class)
        visible = subprocess.run(
            ["xdotool", "search", "--onlyvisible", "--class", escaped],
            capture_output=True,
            text=True,
            check=False,
        )
        window_id = X11WindowEmbedder._best_window_id(visible)
        if window_id is not None:
            return window_id
        result = subprocess.run(
            ["xdotool", "search", "--class", escaped], capture_output=True, text=True, check=False
        )
        return X11WindowEmbedder._best_window_id(result)

    @staticmethod
    def _find_by_name(window_name: str) -> int | None:
        escaped = re.escape(window_name)
        visible = subprocess.run(
            ["xdotool", "search", "--onlyvisible", "--name", escaped],
            capture_output=True,
            text=True,
            check=False,
        )
        window_id = X11WindowEmbedder._best_window_id(visible)
        if window_id is not None:
            return window_id
        result = subprocess.run(
            ["xdotool", "search", "--name", escaped], capture_output=True, text=True, check=False
        )
        return X11WindowEmbedder._best_window_id(result)

    @staticmethod
    def _last_window_id(result: subprocess.CompletedProcess[str]) -> int | None:
        if result.returncode != 0:
            return None
        candidates = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
        if not candidates:
            return None
        return int(candidates[-1])

    @staticmethod
    def _best_window_id(result: subprocess.CompletedProcess[str]) -> int | None:
        if result.returncode != 0:
            return None
        candidates: list[int] = []
        for line in (result.stdout or "").splitlines():
            try:
                candidates.append(int(line.strip()))
            except ValueError:
                continue
        if not candidates:
            return None
        if len(candidates) == 1:
            return candidates[0]

        best_id = candidates[-1]
        best_area = -1
        for window_id in candidates:
            geometry = subprocess.run(
                ["xdotool", "getwindowgeometry", "--shell", str(window_id)],
                capture_output=True,
                text=True,
                check=False,
            )
            if geometry.returncode != 0:
                continue
            width = height = 0
            has_geometry = False
            for line in (geometry.stdout or "").splitlines():
                if line.startswith("WIDTH="):
                    try:
                        width = int(line[6:])
                        has_geometry = True
                    except ValueError:
                        pass
                elif line.startswith("HEIGHT="):
                    try:
                        height = int(line[7:])
                        has_geometry = True
                    except ValueError:
                        pass
            if not has_geometry:
                continue
            area = width * height
            if area > best_area:
                best_area = area
                best_id = window_id
        return best_id

    def _relax_current_size_hints(self) -> None:
        if not self._relax_size_hints or self._window_id is None:
            return
        xprop = shutil.which("xprop")
        if xprop is None:
            return
        subprocess.run(
            [xprop, "-id", str(self._window_id), "-remove", "WM_NORMAL_HINTS"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def resize(self, width: int, height: int) -> None:
        if self._window_id is None:
            return
        width = max(1, int(width))
        height = max(1, int(height))
        top, bottom = self._vertical_crop
        self._relax_current_size_hints()
        result = subprocess.run(
            ["xdotool", "windowsize", str(self._window_id), str(width), str(height + top + bottom)],
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            self.clear()
            return
        if self._host_window_id is not None:
            result = subprocess.run(
                (
                    ["xdotool", "windowmove", str(self._window_id), "30000", "30000"]
                    if self._concealed
                    else ["xdotool", "windowmove", "--", str(self._window_id), "0", str(-top)]
                    if top
                    else ["xdotool", "windowmove", str(self._window_id), "0", "0"]
                ),
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                self.clear()

    def reveal(self, width: int, height: int) -> None:
        """Move a concealed mapped client into its host viewport."""
        self._concealed = False
        self.resize(width, height)
        if self._window_id is None:
            raise RuntimeError("X11 client disappeared during reveal")

    def clear(self) -> None:
        self._concealed = False
        self._window_id = None
        self._host_window_id = None
        self._relax_size_hints = False
        self._vertical_crop = (0, 0)

    def set_vertical_crop(self, top: int, bottom: int) -> None:
        """Reserve off-viewport chrome without scaling the application's pixels."""
        if not (0 <= top <= 256 and 0 <= bottom <= 256):
            raise ValueError("Vertical crop must be between 0 and 256 pixels")
        self._vertical_crop = (int(top), int(bottom))
