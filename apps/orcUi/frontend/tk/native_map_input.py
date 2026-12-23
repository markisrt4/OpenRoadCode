# SPDX-License-Identifier: MIT
"""! @brief Shared Tk native map input lifecycle and gesture dispatch."""

import importlib
import logging
import math
import time
import tkinter as tk
from collections.abc import Callable

from ui.navigation import MapRequestHandlerIf


def bind_native_map_input(
    host: tk.Misc,
    handler: MapRequestHandlerIf,
    *,
    disable_follow: Callable[[], None],
    change_zoom: Callable[[float], None],
    rotate: Callable[[float], None],
    change_pitch: Callable[[float], None],
    refresh: Callable[[], None],
    closed: Callable[[], bool],
) -> Callable[[], None]:
    """! @brief Bind mouse and native touch gestures to a Tk host and return its cleanup callback.
    @param host Tk widget hosting the native drawable.
    @param handler Semantic map request sink.
    @param disable_follow Callback disabling vehicle following.
    @param change_zoom Callback applying relative zoom.
    @param rotate Callback applying bearing change in degrees.
    @param change_pitch Callback applying pitch change in degrees.
    @param refresh Callback refreshing active map overlays.
    @param closed Callback reporting whether the host is closed.
    @return Callback stopping native input polling and resetting gestures.
    """
    # Load only for the in-process renderer; legacy remains independent.
    native = importlib.import_module("earthforge")
    pointer = native.PointerInput()
    source = None
    recognizer = native.GestureRecognizer()
    pending = None
    stopped = False

    def manual() -> None:
        disable_follow()

    def pan(right: float, up: float) -> bool:
        manual()
        handler.request_pan_screen(right_px=right, up_px=up)
        return True

    def press(event: tk.Event) -> str:
        if recognizer.contact_count():
            return "break"
        pointer.press(event.x, event.y)
        return "break"

    def move(event: tk.Event) -> str:
        if recognizer.contact_count():
            return "break"
        if pointer.move(event.x, event.y, pan):
            refresh()
        return "break"

    def release(event: tk.Event) -> str:
        if recognizer.contact_count():
            pointer.reset()
            return "break"
        result = pointer.release(event.x, event.y, time.monotonic(), bool(event.state & 1))
        if result == native.PointerRelease.ZOOM_IN:
            manual()
            change_zoom(1)
        elif result == native.PointerRelease.ZOOM_OUT:
            manual()
            change_zoom(-1)
        return "break"

    def wheel(event: tk.Event) -> str:
        steps = 1 if event.num == 4 else -1 if event.num == 5 else event.delta / 120
        if steps:
            manual()
            change_zoom(native.wheel_zoom(steps))
        return "break"

    for sequence, callback in (
        ("<ButtonPress-1>", press),
        ("<B1-Motion>", move),
        ("<ButtonRelease-1>", release),
        ("<MouseWheel>", wheel),
        ("<Button-4>", wheel),
        ("<Button-5>", wheel),
    ):
        host.bind(sequence, callback)

    def stop() -> None:
        nonlocal source, pending, stopped
        stopped = True
        if pending is not None:
            host.after_cancel(pending)
            pending = None
        recognizer.reset()
        pointer.reset()
        source = None

    def poll() -> None:
        nonlocal pending
        pending = None
        if stopped or source is None:
            return
        right = up = zoom = rotation = pitch = 0.0
        for event in source.poll():
            if event.phase == native.PointerPhase.DOWN:
                pointer.reset()
            delta = recognizer.update(event)
            right += delta.right
            up += delta.up
            zoom += delta.zoom
            rotation += delta.rotation
            pitch += delta.pitch
        if any((right, up, zoom, rotation, pitch)):
            manual()
            if right or up:
                pan(right, up)
            if zoom:
                change_zoom(zoom)
            if rotation:
                # Camera bearing rotates the map opposite to finger rotation.
                rotate(-math.degrees(rotation))
            if pitch:
                change_pitch(math.degrees(pitch))
            refresh()
        pending = host.after(16, poll)

    def start() -> None:
        nonlocal source, pending, stopped
        pending = None
        if not host.winfo_ismapped():
            return
        if source is not None or not getattr(native, "xinput2_available", False):
            return
        if closed():
            return
        try:
            source = native.XInput2TouchSource(host.winfo_id())
        except (RuntimeError, OSError) as error:
            logging.getLogger(__name__).warning("XInput2 unavailable: %s", error)
            return
        stopped = False
        logging.getLogger(__name__).debug("XInput2 attached to drawable %#x", host.winfo_id())
        pending = host.after(16, poll)

    def schedule_start(_event=None) -> None:
        nonlocal pending
        if source is None and pending is None:
            pending = host.after(300, start)

    host.bind("<Map>", schedule_start)
    host.bind("<Unmap>", lambda _event: stop())
    host.bind("<Destroy>", lambda _event: stop())
    if host.winfo_ismapped():
        schedule_start()

    return stop
