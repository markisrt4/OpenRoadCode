# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Camera controls shared by the navigation panel layout and callbacks."""

import math
import logging
import time
import importlib
import tkinter as tk
from collections.abc import Callable

from ui.navigation.map_layer_controls import MapLayerAction, MapLayerControls
from ui.navigation.map_platform_if import ExplorationCameraAction, MapPlatform
from ui.navigation.navigation_places_request_handler_if import NavigationCameraState


class NavigationCameraControls:
    """! @brief Map control behavior on the navigation panel's camera state."""

    def _bind_native_pointer(self) -> None:
        # Load only for the in-process renderer; legacy remains independent.
        native = importlib.import_module("earthforge")
        pointer = native.PointerInput()
        host = self._map_host
        source = None
        recognizer = native.GestureRecognizer()
        pending = None
        stopped = False

        def manual() -> None:
            if self._follow_enabled:
                self.set_follow_enabled(False)
                self._request_handler.request_follow(False)

        def pan(right: float, up: float) -> bool:
            manual()
            self._request_handler.request_pan_screen(right_px=right, up_px=up)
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
                self._schedule_active_poi_refresh()
            return "break"

        def release(event: tk.Event) -> str:
            if recognizer.contact_count():
                pointer.reset()
                return "break"
            result = pointer.release(event.x, event.y, time.monotonic(), bool(event.state & 1))
            if result == native.PointerRelease.ZOOM_IN:
                manual()
                self._change_zoom(1)
            elif result == native.PointerRelease.ZOOM_OUT:
                manual()
                self._change_zoom(-1)
            return "break"

        def wheel(event: tk.Event) -> str:
            steps = 1 if event.num == 4 else -1 if event.num == 5 else event.delta / 120
            if steps:
                manual()
                self._change_zoom(native.wheel_zoom(steps))
            return "break"

        for sequence, callback in (
            ("<ButtonPress-1>", press), ("<B1-Motion>", move),
            ("<ButtonRelease-1>", release), ("<MouseWheel>", wheel),
            ("<Button-4>", wheel), ("<Button-5>", wheel),
        ):
            self._map_host.bind(sequence, callback)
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
                    self._change_zoom(zoom)
                if rotation:
                    # Camera bearing rotates the map opposite to finger rotation.
                    self._rotate_native(-math.degrees(rotation))
                if pitch:
                    self._change_pitch(math.degrees(pitch))
                self._schedule_active_poi_refresh()
            pending = host.after(16, poll)

        def start() -> None:
            nonlocal source, pending, stopped
            pending = None
            if not host.winfo_ismapped():
                return
            if source is not None or not getattr(native, "xinput2_available", False):
                return
            if self._places_closed:
                return
            try:
                source = native.XInput2TouchSource(host.winfo_id())
            except (RuntimeError, OSError) as error:
                logging.getLogger(__name__).warning("XInput2 unavailable: %s", error)
                return
            stopped = False
            logging.getLogger(__name__).info("XInput2 attached to drawable %#x", host.winfo_id())
            pending = host.after(16, poll)

        def schedule_start(_event=None) -> None:
            nonlocal pending
            if source is None and pending is None:
                pending = host.after(300, start)

        self._stop_native_pointer = stop
        host.bind("<Map>", schedule_start)
        host.bind("<Unmap>", lambda _event: stop())
        host.bind("<Destroy>", lambda _event: stop())
        if host.winfo_ismapped():
            schedule_start()

    def _rotate_native(self, degrees: float) -> None:
        observe = self.__dict__.get("_observe_camera")
        camera = observe() if observe is not None else None
        if not isinstance(camera, NavigationCameraState):
            return
        self.set_follow_enabled(False)
        self._request_handler.request_follow(False)
        self._request_handler.request_bearing(
            (camera.bearing_rad + math.radians(degrees)) % math.tau
        )

    def _terrain_camera(self, action):
        if (
            self._map_platform is None
            or self._map_platform.state.requested is not MapPlatform.CESIUM
        ):
            return False
        if action is not None:
            self._map_platform.request_camera(ExplorationCameraAction(action))
        return True

    def _sync_renderer_camera(self) -> None:
        if self._terrain_camera(None):
            return
        observe = self.__dict__.get("_observe_camera")
        camera = observe() if observe is not None else self._places_handler.poll_camera_state()
        if not isinstance(camera, NavigationCameraState):
            return
        self._zoom_level = camera.zoom
        self._pitch_rad = camera.pitch_rad
        self._zoom_text.set(f"{camera.zoom:.1f}")
        self._dimension_text.set("2D" if camera.pitch_rad > 0 else "3D")

    def _toggle_follow(self) -> None:
        if self._terrain_camera(None):
            self._map_platform.request_follow(not self._map_platform.state.follow_enabled)
            return
        enabled = not self._follow_enabled
        self.set_follow_enabled(enabled)
        self._request_handler.request_follow(enabled)

    def _pan(self, up: float, right: float) -> None:
        action = (
            "pan-up"
            if up > 0
            else "pan-down"
            if up < 0
            else "pan-right"
            if right > 0
            else "pan-left"
        )
        if self._terrain_camera(action):
            return
        self._map_host.update_idletasks()
        self.set_follow_enabled(False)
        self._request_handler.request_pan_screen(
            right_px=right * max(48, self._map_host.winfo_width() * 0.25),
            up_px=up * max(48, self._map_host.winfo_height() * 0.25),
        )
        self._schedule_active_poi_refresh()

    def change_zoom(self, delta: float) -> None:
        """! @brief Apply a relative zoom request using the current map platform.
        @param self Instance of NavigationCameraControls.
        @param delta Requested change relative to the current zoom level.
        """
        self._change_zoom(delta)

    def _change_zoom(self, delta: float) -> None:
        if self._terrain_camera("zoom-in" if delta > 0 else "zoom-out"):
            return
        self._sync_renderer_camera()
        self._zoom_level = max(1, min(22, self._zoom_level + delta))
        self._zoom_text.set(f"{self._zoom_level:.1f}")
        self._request_handler.request_zoom(self._zoom_level)
        self._schedule_active_poi_refresh()

    def _change_pitch(self, delta_deg: float) -> None:
        if self._terrain_camera("pitch-up" if delta_deg > 0 else "pitch-down"):
            return
        self._sync_renderer_camera()
        pitch_deg = max(0, min(60, math.degrees(self._pitch_rad) + delta_deg))
        self._pitch_rad = math.radians(pitch_deg)
        self.set_follow_enabled(False)
        self._request_handler.request_pitch(self._pitch_rad)
        self._dimension_text.set("2D" if self._pitch_rad > 0 else "3D")

    def _show_3d_view(self) -> None:
        """Tilt and zoom the current viewport around its existing center."""
        self._zoom_level = 17.0
        self._zoom_text.set(f"{self._zoom_level:.1f}")
        self._pitch_rad = math.radians(60.0)
        self.set_follow_enabled(False)
        self._request_handler.request_zoom(self._zoom_level)
        self._request_handler.request_pitch(self._pitch_rad)
        self._dimension_text.set("2D" if self._pitch_rad > 0 else "3D")
        self._schedule_active_poi_refresh()

    def _north_up(self) -> None:
        if self._terrain_camera("north"):
            return
        self.set_follow_enabled(False)
        self._request_handler.request_bearing(0.0)

    def _recenter(self) -> None:
        if self._terrain_camera("recenter"):
            return
        self.set_follow_enabled(True)
        self._request_handler.request_recenter()

    def _toggle_map_dimension(self) -> None:
        """Switch between an overhead view and the tilted building view."""
        if self._terrain_camera("dimension"):
            return
        self._sync_renderer_camera()
        if self._pitch_rad <= 0:
            self._show_3d_view()
            return
        self._pitch_rad = 0.0
        self.set_follow_enabled(False)
        self._request_handler.request_pitch(0.0)
        self._dimension_text.set("3D")
        self._schedule_active_poi_refresh()

    def _apply_layer_controls(self, state: MapLayerControls, terrain: bool) -> None:
        ui = self._theme_bundle.ui
        values = {control.action: control for control in state.controls}
        for action, button in self._layer_buttons.items():
            control = values.get(action)
            available = terrain and control is not None and control.available
            label = (
                control.label
                if control
                else {
                    MapLayerAction.IMAGERY: "Imagery",
                    MapLayerAction.BUILDINGS: "Buildings",
                    MapLayerAction.ROADS: "Roads",
                    MapLayerAction.PLACES: "Places",
                    MapLayerAction.RELIEF: "Relief",
                    MapLayerAction.HEIGHT: "Height 1×",
                    MapLayerAction.CUES: "Terrain cues",
                    MapLayerAction.GRID: "Grid",
                }[action]
            )
            enabled = available and control.enabled
            text = (
                label if action is MapLayerAction.HEIGHT else f"{'●' if enabled else '○'} {label}"
            )
            button.configure(
                text=text,
                state="normal" if available else "disabled",
                fg=ui.accent_primary if enabled else ui.control_text,
            )

    def _show_map_controls_page(self, name: str) -> None:
        """Replace drawer contents without changing the native viewport."""
        if name not in self._map_control_pages:
            raise ValueError("Unknown map controls page")
        for page in self._map_control_pages.values():
            page.grid_remove()
        self._map_control_pages[name].grid(row=0, column=0, sticky="nsew")
        self._map_controls_page = name

    def _request_layer(self, action: MapLayerAction) -> None:
        if self._map_platform is not None:
            self._map_platform.request_layer(action)

    def _reset_map_view(self) -> None:
        if not self._terrain_camera("reset"):
            self._recenter()

    def _toggle_map_controls_drawer(self) -> None:
        controls = self.__dict__.get("_experience_controls")
        if controls is not None:
            controls.close_drawer()
        self._drawer_handler.request_map_controls_expanded(not self._drawer_state.expanded)

    def _control(
        self, parent: tk.Misc, text: str, command: Callable[[], None], foreground: str
    ) -> tk.Button:
        ui = self._drawer_theme
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=ui.control_background,
            fg=foreground,
            activebackground=ui.control_active,
            activeforeground=ui.control_text,
            disabledforeground=ui.text_muted,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=ui.border,
            highlightcolor=ui.accent_primary,
            font=("Sans", -14, "bold"),
            borderwidth=0,
            padx=3,
            pady=0,
            cursor="hand2",
        )
