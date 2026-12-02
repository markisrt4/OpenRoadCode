# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Tests for semantic native map requests."""

import math
import unittest

from controllers.map_renderer.map_request_handler import MapRequestHandler
from ui.navigation import GeoPoint, MapMarker, MapMarkerKind


class FakeRenderer:
    def __init__(self) -> None:
        self.cameras: list[tuple[float, float, float, float, float]] = []
        self.poi_focus: list[tuple[str | None, bool]] = []
        self.poi_results: list[dict[str, object]] = []
        self.zooms: list[float] = []
        self.bearings: list[float] = []
        self.pitches: list[float] = []
        self.screen_pans: list[tuple[float, float]] = []
        self.follow_states: list[bool] = []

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
        self.cameras.append((latitude, longitude, zoom, bearing, pitch))

    def set_follow(self, enabled: bool) -> None:
        self.follow_states.append(enabled)

    def set_zoom(self, zoom: float) -> None:
        self.zooms.append(zoom)

    def set_bearing(self, bearing: float) -> None:
        self.bearings.append(bearing)

    def set_pitch(self, pitch: float) -> None:
        self.pitches.append(pitch)

    def pan_screen(self, right_px: float, up_px: float) -> None:
        self.screen_pans.append((right_px, up_px))

    def set_poi_focus(self, category: str | None, enabled: bool = True) -> None:
        self.poi_focus.append((category, enabled))

    def set_poi_results(self, geojson: dict[str, object]) -> None:
        self.poi_results.append(geojson)

    def fit_bounds(
        self, south: float, west: float, north: float, east: float, padding: float = 40.0
    ) -> None:
        raise AssertionError("Unexpected bounds request")

    def fit_dataset(self, padding: float = 24.0) -> None:
        raise AssertionError("Unexpected dataset request")

    def poi_features(self) -> list[object]:
        features = self.poi_results[-1]["features"]
        assert isinstance(features, list)
        return features


class MapRequestHandlerTest(unittest.TestCase):
    def test_business_icon_is_attached_only_to_explicit_search_results_and_replayed(self) -> None:
        renderer = FakeRenderer()
        handler = MapRequestHandler(renderer, center=GeoPoint(0, 0))
        handler.request_poi_results(
            (
                MapMarker(
                    "store",
                    GeoPoint(0, 0),
                    MapMarkerKind.SEARCH_RESULT,
                    "McDonald's",
                    icon_id="mcdonalds",
                ),
            ),
            "food",
        )
        feature = renderer.poi_features()[0]
        assert isinstance(feature, dict)
        properties = feature["properties"]
        self.assertEqual(properties["brand_icon"], "business:mcdonalds")
        self.assertTrue(properties["brand_icon_png"])
        handler.refresh_renderer_state()
        replayed = renderer.poi_features()[0]
        assert isinstance(replayed, dict)
        self.assertEqual(replayed["properties"], properties)
        handler.request_poi_results((), "")
        self.assertEqual(renderer.poi_results[-1]["features"], [])

    def setUp(self) -> None:
        self.renderer = FakeRenderer()
        self.follow_changes: list[bool] = []
        self.handler = MapRequestHandler(
            self.renderer,
            center=GeoPoint(math.radians(42.8), math.radians(-83.0)),
            on_follow_changed=self.follow_changes.append,
        )

    def test_manual_mode_stops_renderer_follow_and_recenter_resumes_it(self) -> None:
        self.handler.request_follow(False)
        self.handler.update_follow_center(GeoPoint(math.radians(42.81), math.radians(-83.02)))
        self.assertEqual(self.renderer.follow_states, [False])
        self.assertEqual(self.renderer.cameras, [])
        self.handler.request_recenter()
        self.assertEqual(self.renderer.follow_states, [False, True])
        self.assertAlmostEqual(self.renderer.cameras[-1][0], 42.81)

    def test_enabling_follow_immediately_replays_current_camera_controls(self) -> None:
        self.handler.request_bearing(math.radians(45))
        self.handler.request_pitch(math.radians(30))
        self.handler.request_zoom(18)
        self.handler.request_follow(True)
        for actual, expected in zip(self.renderer.cameras[-1][2:], (18, 45, 30), strict=True):
            self.assertAlmostEqual(actual, expected)

    def test_renderer_camera_is_retained_for_screen_reentry_without_feedback_commands(self) -> None:
        self.handler.request_follow(False)
        self.handler.observe_camera(
            GeoPoint(math.radians(42.81), math.radians(-83.02)),
            18.5,
            math.radians(25),
            math.radians(40),
        )
        self.assertEqual(self.renderer.cameras, [])
        self.handler.refresh_renderer_state()
        camera = self.renderer.cameras[-1]
        for actual, expected in zip(camera, (42.81, -83.02, 18.5, 25, 40), strict=True):
            self.assertAlmostEqual(actual, expected)
        self.assertFalse(self.handler.follow_enabled)

    def test_zoom_preserves_follow_mode(self) -> None:
        self.handler.request_zoom(14.0)
        self.assertTrue(self.handler.follow_enabled)
        self.assertEqual(self.follow_changes, [])
        self.assertEqual(self.renderer.zooms[-1], 14.0)

    def test_zoom_preserves_manual_mode(self) -> None:
        self.handler.request_follow(False)
        self.follow_changes.clear()
        self.handler.request_zoom(14.0)
        self.assertFalse(self.handler.follow_enabled)
        self.assertEqual(self.follow_changes, [])
        self.assertEqual(self.renderer.zooms[-1], 14.0)

    def test_screen_pan_is_relative_and_disables_follow(self) -> None:
        self.handler.request_pan_screen(right_px=100.0, up_px=50.0)
        self.assertFalse(self.handler.follow_enabled)
        self.assertEqual(self.renderer.screen_pans, [(100.0, 50.0)])
        self.assertEqual(self.renderer.cameras, [])

    def test_pitch_is_renderer_relative(self) -> None:
        self.handler.request_pitch(math.radians(30.0))
        self.assertFalse(self.handler.follow_enabled)
        self.assertAlmostEqual(self.renderer.pitches[-1], 30.0)
        self.assertEqual(self.renderer.cameras, [])

    def test_bearing_is_renderer_relative(self) -> None:
        self.handler.request_bearing(math.radians(90.0))
        self.assertFalse(self.handler.follow_enabled)
        self.assertAlmostEqual(self.renderer.bearings[-1], 90.0)
        self.assertEqual(self.renderer.cameras, [])

    def test_recenter_restores_follow(self) -> None:
        self.handler.request_follow(False)
        self.handler.update_follow_center(GeoPoint(math.radians(42.9), math.radians(-83.1)))
        self.handler.request_recenter()
        self.assertTrue(self.handler.follow_enabled)
        self.assertEqual(self.follow_changes, [False, True])
        camera = self.renderer.cameras[-1]
        self.assertAlmostEqual(camera[0], 42.9)
        self.assertAlmostEqual(camera[1], -83.1)

    def test_center_on_updates_camera_and_disables_follow(self) -> None:
        self.handler.request_center_on(GeoPoint(math.radians(43.0), math.radians(-83.2)))
        self.assertFalse(self.handler.follow_enabled)
        camera = self.renderer.cameras[-1]
        self.assertAlmostEqual(camera[0], 43.0)
        self.assertAlmostEqual(camera[1], -83.2)

    def test_pan_north_updates_camera_and_disables_follow(self) -> None:
        self.handler.request_pan(north_m=1000.0, east_m=0.0)
        self.assertFalse(self.handler.follow_enabled)
        self.assertEqual(self.follow_changes, [False])
        camera = self.renderer.cameras[-1]
        self.assertGreater(camera[0], 42.8)
        self.assertAlmostEqual(camera[1], -83.0)

    def test_pan_east_updates_camera_and_disables_follow(self) -> None:
        self.handler.request_pan(north_m=0.0, east_m=1000.0)
        self.assertFalse(self.handler.follow_enabled)
        self.assertEqual(self.follow_changes, [False])
        camera = self.renderer.cameras[-1]
        self.assertAlmostEqual(camera[0], 42.8)
        self.assertGreater(camera[1], -83.0)

    def test_follow_bearing_rotates_without_disabling_follow(self) -> None:
        self.handler.update_follow_bearing(math.radians(90.0))
        self.assertTrue(self.handler.follow_enabled)
        self.assertEqual(self.follow_changes, [])
        self.assertAlmostEqual(self.renderer.cameras[-1][3], 90.0)

    def test_follow_bearing_is_ignored_in_manual_mode(self) -> None:
        self.handler.request_follow(False)
        self.renderer.cameras.clear()
        self.handler.update_follow_bearing(math.radians(90.0))
        self.assertEqual(self.renderer.cameras, [])

    def test_follow_camera_updates_center_and_bearing_once(self) -> None:
        point = GeoPoint(math.radians(42.9), math.radians(-83.1))
        self.handler.update_follow_camera(point, math.radians(90.0))
        self.assertTrue(self.handler.follow_enabled)
        self.assertEqual(len(self.renderer.cameras), 1)
        camera = self.renderer.cameras[-1]
        self.assertAlmostEqual(camera[0], 42.9)
        self.assertAlmostEqual(camera[1], -83.1)
        self.assertAlmostEqual(camera[3], 90.0)

    def test_follow_camera_tracks_latest_position_in_manual_mode(self) -> None:
        point = GeoPoint(math.radians(42.9), math.radians(-83.1))
        self.handler.request_follow(False)
        self.renderer.cameras.clear()
        self.handler.update_follow_camera(point, math.radians(90.0))
        self.assertEqual(self.renderer.cameras, [])
        self.handler.request_recenter()
        camera = self.renderer.cameras[-1]
        self.assertAlmostEqual(camera[0], 42.9)
        self.assertAlmostEqual(camera[1], -83.1)

    def _assert_poi_focus_preserves_camera(self, category: str) -> None:
        self.handler = MapRequestHandler(
            self.renderer,
            center=GeoPoint(math.radians(42.8), math.radians(-83.0)),
            zoom_level=12.5,
            pitch_rad=math.radians(45.0),
            follow_enabled=True,
            on_follow_changed=self.follow_changes.append,
        )
        self.handler.request_poi_focus(category)
        self.assertTrue(self.handler.follow_enabled)
        self.assertEqual(self.follow_changes, [])
        self.assertEqual(self.renderer.poi_focus[-1], (category, True))
        self.assertEqual(self.renderer.cameras, [])
        self.assertAlmostEqual(self.handler.zoom_level, 12.5)
        self.assertAlmostEqual(self.handler.pitch_rad, math.radians(45.0))

    def test_fuel_focus_preserves_camera(self) -> None:
        self._assert_poi_focus_preserves_camera("fuel")

    def test_grocery_focus_preserves_camera(self) -> None:
        self._assert_poi_focus_preserves_camera("grocery")

    def test_food_focus_preserves_camera(self) -> None:
        self._assert_poi_focus_preserves_camera("food")

    def test_transit_focus_preserves_camera(self) -> None:
        self._assert_poi_focus_preserves_camera("transit")

    def test_poi_focus_does_not_zoom_out(self) -> None:
        self.handler.request_zoom(16.0)
        self.renderer.cameras.clear()
        self.handler.request_poi_focus("fuel")
        self.assertEqual(self.renderer.poi_focus[-1], ("fuel", True))
        self.assertEqual(self.renderer.cameras, [])

    def test_poi_focus_can_be_toggled_off(self) -> None:
        self.handler.request_poi_focus("fuel")
        self.handler.request_poi_focus("fuel")
        self.assertEqual(self.renderer.poi_focus[-2:], [("fuel", True), ("fuel", False)])

    def test_poi_results_are_serialized_without_changing_camera(self) -> None:
        marker = MapMarker(
            marker_id="poi-1",
            position=GeoPoint(math.radians(42.8), math.radians(-83.0)),
            kind=MapMarkerKind.SEARCH_RESULT,
            label="Lunch",
        )
        self.handler.request_poi_results((marker,), "food")
        self.assertEqual(self.renderer.cameras, [])
        feature = self.renderer.poi_features()[0]
        assert isinstance(feature, dict)
        self.assertEqual(feature["properties"]["name"], "Lunch")
        self.assertEqual(feature["properties"]["category"], "food")
        self.assertAlmostEqual(feature["geometry"]["coordinates"][0], -83.0)
        self.assertAlmostEqual(feature["geometry"]["coordinates"][1], 42.8)


if __name__ == "__main__":
    unittest.main()
