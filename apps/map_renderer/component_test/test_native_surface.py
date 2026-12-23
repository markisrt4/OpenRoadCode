# SPDX-License-Identifier: MIT
"""Run with _earthforge_surface on PYTHONPATH and ORC_MAP_PACK set to
the navigation data root. ORC_SURFACE_CYCLES and ORC_DEFERRED_CYCLES
control repetitions (defaults 1 each, Termux stress baseline 20 and 100).
"""

import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path


def cycles(name="ORC_SURFACE_CYCLES"):
    count = int(os.environ.get(name, "1"))
    if count < 1:
        raise ValueError(f"{name} must be positive")
    return range(count)


def release_and_drain(holder, drain):
    # Drop the only reference here, before attempting a foreign drain.
    holder.clear()
    return drain()


class NativeSurfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk

            import _earthforge_surface as native
        except ImportError as error:
            raise unittest.SkipTest(str(error)) from error

        cls.native = native
        cls.pack = os.environ.get("ORC_MAP_PACK")
        if not cls.pack or not any(Path(cls.pack).rglob("*.mbtiles")):
            raise unittest.SkipTest("Set ORC_MAP_PACK to a navigation root with MBTiles")
        try:
            cls.window = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(str(error)) from error
        cls.addClassCleanup(cls.window.destroy)
        cls.addClassCleanup(native.drain_deferred_surfaces)
        cls.window.geometry("320x240")
        cls.window.update()
        if cls.window.tk.call("tk", "windowingsystem") != "x11":
            raise unittest.SkipTest("Requires Tk X11")
        cls.drawable = cls.window.winfo_id()
        # Only the initial capability probe may skip for EGL failures.
        try:
            cls.open_surface().close()
        except RuntimeError as error:
            if str(error).startswith("Cannot open application X11") or "EGL" in str(error):
                raise unittest.SkipTest(str(error)) from error
            raise

    @classmethod
    def open_surface(cls, pack=None):
        return cls.native.NativeSurface(cls.drawable, pack or cls.pack, -83.05, 42.33, 12)

    def tearDown(self):
        self.assertEqual(self.native.drain_deferred_surfaces(), 0)

    def test_failed_pack_releases_drawable(self):
        descriptors = Path("/proc/self/fd")
        with tempfile.TemporaryDirectory() as empty:
            for _ in cycles():
                before = len(os.listdir(descriptors)) if descriptors.is_dir() else None
                with self.assertRaises((RuntimeError, ValueError)) as failure:
                    with closing(self.open_surface(empty)):
                        self.fail("Empty map pack accepted")
                self.assertNotIn("EGL", str(failure.exception))
                if before is not None:
                    self.assertEqual(len(os.listdir(descriptors)), before)
                with closing(self.open_surface()) as surface:
                    self.assertTrue(surface.render(time.monotonic()))

    def test_close_during_loading_and_pending_redraw(self):
        for _ in cycles():
            with closing(self.open_surface()) as surface:
                self.assertFalse(surface.geography_ready())
                # First render advances FeatureStream. Request another view
                # and close without waiting for data or servicing the redraw.
                self.assertTrue(surface.render(time.monotonic()))
                surface.set_camera(-83.15, 42.38, 13, 0, 0, False)
                self.assertAlmostEqual(surface.view()[0], -83.15, places=5)
                surface.close()
                surface.close()
                with self.assertRaisesRegex(RuntimeError, "Surface is closed"):
                    surface.render(time.monotonic())
                self.assertEqual(self.native.drain_deferred_surfaces(), 0)

    def test_foreign_release_requires_owner_drain(self):
        drain = self.native.drain_deferred_surfaces
        with ThreadPoolExecutor(max_workers=1) as worker:
            for _ in cycles("ORC_DEFERRED_CYCLES"):
                holder = [self.open_surface()]
                self.assertTrue(holder[0].render(time.monotonic()))
                self.assertEqual(worker.submit(release_and_drain, holder, drain).result(), 0)
                self.assertEqual(drain(), 1)
                self.assertEqual(drain(), 0)

    def assert_camera(self, surface, expected):
        fields = ("longitude", "latitude", "zoom", "bearing", "pitch")
        for field, actual, target in zip(fields, surface.view(), expected, strict=True):
            self.assertAlmostEqual(actual, target, delta=1e-6, msg=field)

    def render_fix(self, surface, position):
        now = time.monotonic()
        surface.set_position(*position, 115, None, None, False, now)
        self.assertTrue(surface.render(now))

    def test_follow_tracks_latest_fix_only_when_enabled(self):
        with closing(self.open_surface()) as surface:
            zoom_and_angles = (12.5, 35, 20)
            surface.set_camera(-83.05, 42.33, *zoom_and_angles, False)
            first = (-83.06, 42.34)
            latest = (-83.08, 42.36)
            surface.set_follow(True)
            self.render_fix(surface, first)
            self.assert_camera(surface, (*first, *zoom_and_angles))

            surface.set_follow(False)
            self.render_fix(surface, latest)
            self.assert_camera(surface, (*first, *zoom_and_angles))
            # Resume from the already sampled fix without new telemetry.
            surface.set_follow(True)
            self.assertTrue(surface.render(time.monotonic()))
            self.assert_camera(surface, (*latest, *zoom_and_angles))

    def test_manual_view_survives_vehicle_updates(self):
        with closing(self.open_surface()) as surface:
            pose = (-83.05, 42.33, 12, 35, 20)
            surface.set_camera(*pose, False)
            surface.set_follow(False)
            self.render_fix(surface, (-83.06, 42.34))
            self.assert_camera(surface, pose)

            self.assertTrue(surface.pan(40, 15))
            center = surface.view()[:2]
            self.assertGreater(abs(center[0] - pose[0]), 1e-6)
            self.render_fix(surface, (-83.07, 42.35))
            self.assert_camera(surface, (*center, *pose[2:]))

            self.assertTrue(surface.zoom(1.5))
            self.render_fix(surface, (-83.08, 42.36))
            self.assert_camera(surface, (*center, 13.5, *pose[3:]))

    def test_resize_live_drawable(self):
        with closing(self.open_surface()) as surface:
            for _ in cycles():
                for width, height in ((320, 240), (480, 300), (240, 320)):
                    self.window.geometry(f"{width}x{height}")
                    self.window.update()
                    self.assertEqual(self.window.winfo_id(), self.drawable)
                    self.assertEqual(
                        (self.window.winfo_width(), self.window.winfo_height()), (width, height)
                    )
                    before = surface.presentation_statistics.presented_frames
                    # EGL may expose the new extent only after a swap.
                    for zoom in (12, 13):
                        surface.set_camera(-83.05, 42.33, zoom, 0, 0, False)
                        self.assertTrue(surface.render(time.monotonic()))
                    self.assertGreater(surface.presentation_statistics.presented_frames, before)
                    center = surface.ground(width / 2, height / 2)
                    self.assertIsNotNone(center)
                    for actual, expected in zip(center, surface.view()[:2], strict=True):
                        self.assertAlmostEqual(actual, expected, delta=0.001)


if __name__ == "__main__":
    unittest.main()
