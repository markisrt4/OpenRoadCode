# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Semantic map request controller for the native renderer."""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from typing import Protocol

from navigationforge.geospatial import wrap_angle
from navigationforge.reference_frames import WGS84_A_M

from common.logging.structured import event
from controllers.poi.business_icons import icon_properties
from ui.navigation import GeoPoint, MapMarker, MapRequestHandlerIf


class _MapCommands(Protocol):
    def set_camera(
        self,
        latitude: float,
        longitude: float,
        zoom: float,
        bearing: float = 0.0,
        pitch: float = 0.0,
        *,
        follow_position: bool = False,
    ) -> None: ...
    def set_follow(self, enabled: bool) -> None: ...
    def pan_screen(self, right_px: float, up_px: float) -> None: ...
    def set_zoom(self, zoom: float) -> None: ...
    def set_bearing(self, bearing: float) -> None: ...
    def set_pitch(self, pitch: float) -> None: ...
    def set_poi_focus(self, category: str | None, enabled: bool = True) -> None: ...
    def set_poi_results(self, geojson: dict[str, object]) -> None: ...
    def fit_bounds(
        self, south: float, west: float, north: float, east: float, padding: float = 40.0
    ) -> None: ...
    def fit_dataset(self, padding: float = 24.0) -> None: ...


class MapRequestHandler(MapRequestHandlerIf):
    """Maintain user-controlled camera state and issue native map commands."""

    def __init__(
        self,
        renderer: _MapCommands,
        *,
        center: GeoPoint,
        zoom_level: float = 16.5,
        bearing_rad: float = 0.0,
        pitch_rad: float = 0.0,
        follow_enabled: bool = True,
        camera_initialized: bool = True,
        on_follow_changed: Callable[[bool], None] | None = None,
    ) -> None:
        self._renderer = renderer
        self._center = center
        self._follow_center = center
        self._zoom_level = zoom_level
        self._bearing_rad = bearing_rad
        self._pitch_rad = pitch_rad
        self._follow_enabled = follow_enabled
        self._camera_borrowed = False
        self._camera_initialized = camera_initialized
        self._poi_focus: set[str] = set()
        self._poi_results_geojson: dict[str, object] = {
            "type": "FeatureCollection",
            "features": [],
        }
        self._on_follow_changed = on_follow_changed

    @property
    def camera_borrowed(self) -> bool:
        return self._camera_borrowed

    def borrow_camera(self) -> None:
        """Suspend rendered vehicle follow while retaining its navigation settings."""
        self._camera_borrowed = True
        self._renderer.set_follow(False)

    def restore_camera(self) -> None:
        """Resume the retained manual camera or latest vehicle follow position."""
        if not self._camera_borrowed:
            return
        self._camera_borrowed = False
        self._send_camera()
        self.request_follow(self._follow_enabled)

    @property
    def follow_enabled(self) -> bool:
        return self._follow_enabled

    @property
    def camera_initialized(self) -> bool:
        return self._camera_initialized

    @property
    def zoom_level(self) -> float:
        return self._zoom_level

    @property
    def bearing_rad(self) -> float:
        return self._bearing_rad

    @property
    def pitch_rad(self) -> float:
        return self._pitch_rad

    @property
    def poi_focus(self) -> frozenset[str]:
        return frozenset(self._poi_focus)

    def observe_camera(
        self, center: GeoPoint, zoom: float, bearing_rad: float, pitch_rad: float
    ) -> None:
        """Retain the actual rendered camera without issuing another command."""
        if self._camera_borrowed:
            return
        self._center = center
        self._zoom_level = zoom
        self._bearing_rad = bearing_rad
        self._pitch_rad = pitch_rad
        self._camera_initialized = True

    def request_recenter(self) -> None:
        event(
            logging.getLogger("map_renderer.position"),
            logging.INFO,
            "camera.recenter_requested",
            "Map recenter requested",
            camera_initialized=self._camera_initialized,
        )
        self._center = self._follow_center
        self.request_follow(True)

    def request_follow(self, enabled: bool) -> None:
        self._follow_enabled = enabled
        self._renderer.set_follow(enabled)
        if enabled:
            self._center = self._follow_center
            self._send_camera(follow_position=True)
        if self._on_follow_changed is not None:
            self._on_follow_changed(enabled)

    def request_center_on(self, position: GeoPoint) -> None:
        self._center = position
        self._camera_initialized = True
        self.request_follow(False)
        self._send_camera()

    def request_pan(self, north_m: float, east_m: float) -> None:
        self._pan_geographic(north_m=north_m, east_m=east_m)

    def request_pan_screen(self, right_px: float, up_px: float) -> None:
        self.request_follow(False)
        self._renderer.pan_screen(right_px, up_px)

    def request_zoom(self, zoom_level: float) -> None:
        self._zoom_level = zoom_level
        self._renderer.set_zoom(zoom_level)

    def request_bearing(self, bearing_rad: float) -> None:
        self._bearing_rad = bearing_rad
        self.request_follow(False)
        self._renderer.set_bearing(math.degrees(bearing_rad))

    def request_pitch(self, pitch_rad: float) -> None:
        self._pitch_rad = pitch_rad
        self.request_follow(False)
        self._renderer.set_pitch(math.degrees(pitch_rad))

    def request_poi_focus(self, category: str | None) -> None:
        if category is None:
            for active in tuple(self._poi_focus):
                self._renderer.set_poi_focus(active, False)
            self._poi_focus.clear()
            return
        enabled = category not in self._poi_focus
        if enabled:
            self._poi_focus.add(category)
        else:
            self._poi_focus.remove(category)
        self._renderer.set_poi_focus(category, enabled)

    def request_poi_results(self, markers: tuple[MapMarker, ...], category: str) -> None:
        features: list[dict[str, object]] = []
        for marker in markers:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [
                            math.degrees(marker.position.longitude_rad),
                            math.degrees(marker.position.latitude_rad),
                        ],
                    },
                    "properties": {
                        "id": marker.marker_id,
                        "name": marker.label or "",
                        "category": category,
                        **icon_properties(marker.icon_id),
                    },
                }
            )
        self._poi_results_geojson = {"type": "FeatureCollection", "features": features}
        self._renderer.set_poi_results(self._poi_results_geojson)

    def request_style(self, style_id: str) -> None:
        del style_id

    def request_fit_bounds(
        self, south: float, west: float, north: float, east: float, padding: float = 60.0
    ) -> None:
        """Frame explicit bounds and suspend follow so the result stays visible."""
        self.request_follow(False)
        self._renderer.fit_bounds(south, west, north, east, padding)

    def request_dataset_overview(self, padding: float = 24.0) -> None:
        """Frame the installed offline dataset without inventing a position."""
        self._renderer.fit_dataset(padding)

    def refresh_renderer_state(
        self,
        *,
        zoom_level: float | None = None,
        bearing_rad: float | None = None,
        pitch_rad: float | None = None,
    ) -> None:
        """Replay state, optionally with a non-persistent presentation camera."""
        self._send_camera(
            zoom_level=zoom_level,
            bearing_rad=bearing_rad,
            pitch_rad=pitch_rad,
            follow_position=self._follow_enabled,
        )
        self._renderer.set_poi_results(self._poi_results_geojson)
        for category in self._poi_focus:
            self._renderer.set_poi_focus(category, True)

    def update_follow_center(self, position: GeoPoint) -> None:
        self.update_follow_camera(position)

    def update_follow_bearing(self, bearing_rad: float) -> None:
        if not self._follow_enabled:
            return
        self._bearing_rad = bearing_rad
        self._send_camera(follow_position=True)

    def update_follow_camera(
        self,
        position: GeoPoint,
        bearing_rad: float | None = None,
    ) -> None:
        self._follow_center = position
        self._camera_initialized = True
        if not self._follow_enabled:
            return
        self._center = position
        if bearing_rad is not None:
            self._bearing_rad = bearing_rad
        self._send_camera(follow_position=True)

    def _pan_geographic(self, *, north_m: float, east_m: float) -> None:
        if not self._camera_initialized:
            return
        latitude_rad = self._center.latitude_rad + north_m / WGS84_A_M
        latitude_rad = max(-math.pi / 2, min(math.pi / 2, latitude_rad))
        cos_latitude = max(1.0e-6, math.cos(latitude_rad))
        longitude_rad = self._center.longitude_rad + east_m / (WGS84_A_M * cos_latitude)
        self._center = GeoPoint(latitude_rad, wrap_angle(longitude_rad), self._center.altitude_m)
        self.request_follow(False)
        self._send_camera()

    def _send_camera(
        self,
        *,
        zoom_level: float | None = None,
        bearing_rad: float | None = None,
        pitch_rad: float | None = None,
        follow_position: bool = False,
    ) -> None:
        if not self._camera_initialized or self._camera_borrowed:
            return
        kwargs = {"follow_position": True} if follow_position else {}
        self._renderer.set_camera(
            latitude=math.degrees(self._center.latitude_rad),
            longitude=math.degrees(self._center.longitude_rad),
            zoom=self._zoom_level if zoom_level is None else zoom_level,
            bearing=math.degrees(self._bearing_rad if bearing_rad is None else bearing_rad),
            pitch=math.degrees(self._pitch_rad if pitch_rad is None else pitch_rad),
            **kwargs,
        )
