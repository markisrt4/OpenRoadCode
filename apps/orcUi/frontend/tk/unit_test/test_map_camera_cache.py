# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Tests for cached native-map camera startup."""

import math
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from controllers.cache import PersistentCache
from controllers.map_renderer.map_camera_runtime import MapCameraRuntime
from controllers.map_renderer.map_request_handler import MapRequestHandler
from controllers.navigation import PositionSnapshotCache, PositionState
from ui.navigation import GeoPoint


class FakeRenderer:
    """! @brief Renderer double recording camera and place operations for assertions."""

    def __init__(self) -> None:
        """! @brief Initialize the renderer double's recorded calls.
        @param self Instance of FakeRenderer.
        """
        self.cameras: list[tuple[float, float, float, float, float]] = []

    def set_camera(
        self,
        latitude: float,
        longitude: float,
        zoom: float,
        bearing: float = 0.0,
        pitch: float = 0.0,
        *,
        follow_position: bool = False,
    ) -> None:
        """! @brief Record the requested camera view on the renderer double.
        @param self Instance of FakeRenderer.
        @param latitude Camera latitude in degrees.
        @param longitude Camera longitude in degrees.
        @param zoom Renderer-specific zoom level.
        @param bearing Camera heading in degrees.
        @param pitch Camera tilt in degrees.
        @param follow_position Whether the camera should follow the position feed.
        """
        self.cameras.append((latitude, longitude, zoom, bearing, pitch))

    def set_zoom(self, zoom_level: float) -> None:
        """! @brief Record the requested zoom on the renderer double.
        @param self Instance of FakeRenderer.
        @param zoom_level Renderer-specific zoom level.
        """
        del zoom_level

    def set_poi_focus(self, category: str | None, enabled: bool = True) -> None:
        """! @brief Record the requested POI category and focus state.
        @param self Instance of FakeRenderer.
        @param category Requested place category, or None to clear it.
        @param enabled Whether the feature begins enabled in this case.
        """
        del category, enabled

    def set_poi_results(self, geojson: dict[str, object]) -> None:
        """! @brief Record map marker data for assertion by the test.
        @param self Instance of FakeRenderer.
        @param geojson Feature payload to record on the fake renderer.
        """
        del geojson


class MapCameraCacheTest(unittest.TestCase):
    """! @brief Exercise map camera cache with isolated dependencies."""

    def test_cached_position_can_seed_camera(self) -> None:
        """! @brief Verify that cached position can seed camera.
        @param self Instance of MapCameraCacheTest.
        """
        with TemporaryDirectory() as directory:
            cache = PositionSnapshotCache(PersistentCache(Path(directory)))
            cache.store(
                PositionState(
                    received_at=datetime(2026, 9, 1, 12, 0, 0),
                    latitude_deg=42.8028,
                    longitude_deg=-83.0127,
                    altitude_m=230.0,
                    fix_mode=3,
                    source="navigation-service-android",
                )
            )

            point = MapCameraRuntime._load_cached_center(
                Path(directory),
                clock=lambda: datetime(2026, 9, 1, 12, 30, 0),
            )

            self.assertIsNotNone(point)
            assert point is not None
            self.assertAlmostEqual(42.8028, math.degrees(point.latitude_rad))
            self.assertAlmostEqual(-83.0127, math.degrees(point.longitude_rad))
            self.assertEqual(230.0, point.altitude_m)

    def test_expired_cached_position_does_not_seed_camera(self) -> None:
        """! @brief Verify that expired cached position does not seed camera.
        @param self Instance of MapCameraCacheTest.
        """
        with TemporaryDirectory() as directory:
            cache = PositionSnapshotCache(PersistentCache(Path(directory)))
            cache.store(
                PositionState(
                    received_at=datetime(2026, 9, 1, 12, 0, 0),
                    latitude_deg=42.8028,
                    longitude_deg=-83.0127,
                    fix_mode=3,
                )
            )

            point = MapCameraRuntime._load_cached_center(
                Path(directory),
                clock=lambda: datetime(2026, 9, 2, 12, 0, 1),
            )

            self.assertIsNone(point)

    def test_utc_cached_position_can_seed_camera_with_a_local_clock(self) -> None:
        received = datetime(2026, 9, 1, 12, tzinfo=timezone.utc)
        with TemporaryDirectory() as directory:
            cache_dir = Path(directory)
            PositionSnapshotCache(PersistentCache(cache_dir)).store(
                PositionState(
                    received_at=received, latitude_deg=42.8, longitude_deg=-83.0, fix_mode=3
                )
            )
            for age, expected in ((-1, False), (30, True), (61, False)):
                with self.subTest(age=age):
                    local_now = datetime.fromtimestamp(received.timestamp() + age)
                    point = MapCameraRuntime._load_cached_center(
                        cache_dir, clock=lambda: local_now, max_age_seconds=60
                    )
                    self.assertEqual(point is not None, expected)

    def test_cache_miss_does_not_publish_placeholder_camera(self) -> None:
        """! @brief Verify that cache miss does not publish placeholder camera.
        @param self Instance of MapCameraCacheTest.
        """
        renderer = FakeRenderer()
        handler = MapRequestHandler(
            renderer,
            center=GeoPoint(latitude_rad=0.0, longitude_rad=0.0),
            camera_initialized=False,
        )

        handler.refresh_renderer_state()
        handler.request_zoom(14.0)
        handler.update_follow_bearing(math.radians(90.0))

        self.assertEqual([], renderer.cameras)

    def test_first_real_fix_initializes_camera(self) -> None:
        """! @brief Verify that first real fix initializes camera.
        @param self Instance of MapCameraCacheTest.
        """
        renderer = FakeRenderer()
        handler = MapRequestHandler(
            renderer,
            center=GeoPoint(latitude_rad=0.0, longitude_rad=0.0),
            camera_initialized=False,
        )

        handler.update_follow_camera(
            GeoPoint(
                latitude_rad=math.radians(42.8028),
                longitude_rad=math.radians(-83.0127),
            )
        )

        self.assertEqual(1, len(renderer.cameras))
        self.assertAlmostEqual(42.8028, renderer.cameras[0][0])
        self.assertAlmostEqual(-83.0127, renderer.cameras[0][1])

    def test_zero_zero_is_valid_when_explicitly_initialized(self) -> None:
        """! @brief Verify that zero zero is valid when explicitly initialized.
        @param self Instance of MapCameraCacheTest.
        """
        renderer = FakeRenderer()
        handler = MapRequestHandler(
            renderer,
            center=GeoPoint(latitude_rad=0.0, longitude_rad=0.0),
            camera_initialized=True,
        )

        handler.refresh_renderer_state()

        self.assertEqual(1, len(renderer.cameras))
        self.assertEqual(0.0, renderer.cameras[0][0])
        self.assertEqual(0.0, renderer.cameras[0][1])


if __name__ == "__main__":
    unittest.main()
