"""! @brief Exercise real map-selector geometry and semantic requests."""

import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock

from apps.orcUi.frontend.tk.map_platform_bar import MapPlatformBar
from apps.orcUi.frontend.tk.navigation_screen import NavigationScreen
from ui.navigation.map_platform_if import MapPlatform, MapPlatformState
from ui.theme import load_theme_bundle


class MapPlatformBarTest(unittest.TestCase):
    """! @brief Exercise map platform bar with isolated dependencies."""

    def setUp(self):
        """! @brief Initialize fresh test dependencies before each case.
        @param self Instance of MapPlatformBarTest.
        """
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.addCleanup(self.root.destroy)
        self.root.geometry("480x340")
        self.handler = Mock()
        project = Path(__file__).resolve().parents[5]
        theme = load_theme_bundle(project / "resources/themes/orc-dark.css")
        self.bar = MapPlatformBar(self.root, handler=self.handler, theme=theme)
        self.bar.pack(fill=tk.X)

    def test_selector_emits_requests_and_keeps_long_status_visible(self):
        """! @brief Verify that selector emits requests and keeps long status visible.
        @param self Instance of MapPlatformBarTest.
        """
        self.bar._buttons[MapPlatform.EARTH].invoke()
        self.handler.request_platform.assert_called_once_with(MapPlatform.EARTH)
        self.bar.set_state(
            MapPlatformState(
                MapPlatform.EARTH,
                MapPlatform.EARTH,
                False,
                "Earth — ORC GPS; route/POI overlays remain on MapLibre",
            )
        )
        self.root.update()
        self.bar._chase.invoke()
        self.handler.request_chase.assert_called_once()
        self.assertLess(self.bar.winfo_height(), 170)
        self.assertGreaterEqual(self.bar._status.winfo_height(), self.bar._status.winfo_reqheight())

    def test_pending_startup_disables_duplicate_platform_and_chase_actions(self):
        """! @brief Verify that pending startup disables duplicate platform and chase actions.
        @param self Instance of MapPlatformBarTest.
        """
        self.bar.set_state(MapPlatformState(requested=MapPlatform.EARTH, busy=True))
        self.bar._buttons[MapPlatform.EARTH].invoke()
        self.bar._chase.invoke()
        self.handler.request_platform.assert_not_called()
        self.handler.request_chase.assert_not_called()


class MapPlatformPollTest(unittest.TestCase):
    """! @brief Exercise map platform poll with isolated dependencies."""

    def test_experience_request_before_host_launch_is_applied_after_launch(self):
        """! @brief Verify that experience request before host launch is applied after launch.
        @param self Instance of MapPlatformPollTest.
        """
        screen = object.__new__(NavigationScreen)
        screen._map_started = False
        screen._pending_platform = None
        screen._last_platform = MapPlatform.MAPLIBRE
        screen._panel = Mock(map_host_size=(800, 500), map_host_window_id=123)
        screen._map_platform = Mock(state=MapPlatformState())
        screen._map_runtime = Mock()
        screen.request_map_platform(MapPlatform.CESIUM)
        screen._map_platform.request_platform.assert_not_called()
        screen._start_map_renderer()
        screen._map_runtime.launch.assert_called_once_with(123)
        screen._map_platform.request_platform.assert_called_once_with(MapPlatform.CESIUM)
        self.assertIsNone(screen._pending_platform)

    def test_returning_to_map_restores_the_remembered_terrain_experience(self):
        """! @brief Verify that returning to map restores the remembered terrain experience.
        @param self Instance of MapPlatformPollTest.
        """
        screen = object.__new__(NavigationScreen)
        screen._pending_platform = None
        screen._last_platform = MapPlatform.CESIUM
        screen._panel = Mock(map_host_size=(800, 500), map_host_window_id=123)
        screen._map_platform = Mock(state=MapPlatformState())
        screen._map_runtime = Mock()
        screen._start_map_renderer()
        screen._map_platform.request_platform.assert_called_once_with(MapPlatform.CESIUM)

    def test_stale_poll_does_not_touch_destroyed_or_replaced_widgets(self):
        """! @brief Verify that stale poll does not touch destroyed or replaced widgets.
        @param self Instance of MapPlatformPollTest.
        """
        screen = object.__new__(NavigationScreen)
        screen._platform_generation = 2
        screen._panel = Mock()
        screen._map_platform = Mock()
        screen._platform_bar = Mock()
        screen._host = Mock()
        screen._poll_platform(1)
        screen._map_platform.resize.assert_not_called()
        screen._platform_bar.set_state.assert_not_called()
        screen._host.schedule_ui_callback.assert_not_called()


def test_inline_map_terrain_toggle_emits_semantic_requests_and_blocks_busy_clicks():
    """! @brief Verify that inline map terrain toggle emits semantic requests and blocks busy
        clicks.
    """
    from apps.orcUi.frontend.tk.map_platform_bar import MapPlatformToggle

    button = object.__new__(MapPlatformToggle)
    button._on_state = None
    button.configure = Mock()
    button._handler = Mock()
    button.set_state(MapPlatformState())
    assert button.configure.call_args.kwargs["text"] == "Terrain ⇄"
    button._toggle()
    button._handler.request_platform.assert_called_with(MapPlatform.CESIUM)
    button.set_state(MapPlatformState(active=MapPlatform.CESIUM, requested=MapPlatform.CESIUM))
    assert button.configure.call_args.kwargs["text"] == "Map ⇄"
    button._toggle()
    button._handler.request_platform.assert_called_with(MapPlatform.MAPLIBRE)
    button._handler.reset_mock()
    button.set_state(MapPlatformState(busy=True))
    button._toggle()
    button._handler.request_platform.assert_not_called()


def test_loading_cover_notification_precedes_browser_launch():
    """! @brief Verify that loading cover notification precedes browser launch."""
    from apps.orcUi.frontend.tk.map_platform_bar import MapPlatformToggle

    button = object.__new__(MapPlatformToggle)
    events = []
    button.configure = Mock()
    button._on_state = lambda state: events.append(("cover", state.busy))
    button._handler = Mock()
    button._handler.request_platform.side_effect = lambda _: events.append(("launch", True))
    button.set_state(MapPlatformState())
    button._toggle()
    assert events == [("cover", True), ("launch", True)]
