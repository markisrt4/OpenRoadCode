"""! @brief POI-scoped Earth requests, offline presentation, and popup lifecycle."""

import tkinter as tk
import unittest
from unittest.mock import Mock

from apps.orcUi.frontend.tk.navigation_panel import NavigationPanel
from apps.orcUi.frontend.tk.navigation_poi_actions import poll_poi_launch_results
from controllers.navigation.map_controls_drawer_controller import MapControlsDrawerController
from ui.navigation import GeoPoint
from ui.navigation.navigation_places_request_handler_if import (
    NavigationPlacesRequestHandlerIf,
    PlaceActionResult,
)
from ui.navigation.poi_models import PoiAction, PoiActionKind, PoiCategory, PointOfInterest


class EarthPoiControlTest(unittest.TestCase):
    """! @brief Exercise earth POI control with isolated dependencies."""

    def setUp(self):
        """! @brief Initialize fresh test dependencies before each case.
        @param self Instance of EarthPoiControlTest.
        """
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        self.root.geometry("580x340")
        self.places = Mock(spec=NavigationPlacesRequestHandlerIf)
        self.places.poll_search_result.return_value = None
        self.places.poll_selected.return_value = None
        self.places.poll_action_result.return_value = None
        self.places.poll_camera_interaction.return_value = False
        self.places.poll_camera_state.return_value = None
        self.places.request_action.return_value = 7
        handler = Mock(zoom_level=16.5, pitch_rad=0.0)
        self.panel = NavigationPanel(
            self.root,
            map_request_handler=handler,
            places_handler=self.places,
            drawer_handler=MapControlsDrawerController(),
        )
        self.panel.pack(fill=tk.BOTH, expand=True)
        self.root.update()
        self.action = PoiAction(
            PoiActionKind.OPEN_WEBSITE,
            "Explore in Google Earth",
            provider_id="google-earth-explore",
            uri="https://earth.google.com/web/search/42,-83",
        )
        self.poi = PointOfInterest(
            "poi", "Selected place", PoiCategory.OTHER, GeoPoint(0.7, -1.4), actions=(self.action,)
        )

    def show(self, poi=None):
        """! @brief Present the supplied POI and return the resulting card state.
        @param self Instance of EarthPoiControlTest.
        @param poi Point of interest shown by the navigation test double.
        """
        self.panel._show_poi_card(poi or self.poi)
        self.root.update()
        return self.panel._earth_button

    def test_globe_only_appears_in_poi_popup_and_launches_its_exact_destination(self):
        """! @brief Verify that globe only appears in POI popup and launches its exact destination.
        @param self Instance of EarthPoiControlTest.
        """
        self.assertIsNone(self.panel._earth_button)
        self.assertFalse(any(isinstance(w, tk.Toplevel) for w in self.panel.winfo_children()))
        button = self.show()
        self.assertIs(button.winfo_toplevel(), self.panel._poi_card)
        self.assertTrue(self.panel._earth_icon.transparency_get(0, 0))
        self.assertFalse(self.panel._earth_icon.transparency_get(23, 23))
        self.assertGreaterEqual(button.winfo_rootx(), self.panel._poi_card.winfo_rootx())
        self.assertLessEqual(
            button.winfo_rootx() + button.winfo_width(),
            self.panel._poi_card.winfo_rootx() + self.panel._poi_card.winfo_width(),
        )
        button.invoke()
        self.places.request_action.assert_called_once_with(self.poi, self.action)
        self.assertEqual(str(button.cget("state")), "disabled")
        self.places.poll_action_result.return_value = PlaceActionResult(7, "Opened Earth", True)
        poll_poi_launch_results(self.panel)
        self.assertFalse(button.winfo_exists())

    def test_action_row_has_icons_above_labels_and_close_returns_to_map(self):
        """! @brief Verify that action row has icons above labels and close returns to map.
        @param self Instance of EarthPoiControlTest.
        """
        earth = self.show()

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        buttons = {
            child.cget("text"): child
            for child in descendants(self.panel._poi_card)
            if isinstance(child, tk.Button)
        }
        self.assertEqual(set(buttons), {"ORC Map", "Earth", "CLOSE"})
        for button in (buttons["ORC Map"], buttons["Earth"]):
            self.assertEqual(str(button.cget("compound")), "top")
            self.assertTrue(button.cget("image"))
            self.assertLessEqual(
                button.winfo_rooty() + button.winfo_height(),
                self.panel._poi_card.winfo_rooty() + self.panel._poi_card.winfo_height(),
            )
        self.assertGreater(buttons["CLOSE"].winfo_rooty(), earth.winfo_rooty())
        buttons["CLOSE"].invoke()
        self.assertFalse(earth.winfo_exists())
        self.assertTrue(self.panel._map_host.winfo_viewable())
        self.places.request_action.assert_not_called()

    def test_offline_greys_and_disables_icon_and_online_restores_it(self):
        """! @brief Verify that offline greys and disables icon and online restores it.
        @param self Instance of EarthPoiControlTest.
        """
        self.panel._online_mode = Mock(online=False)
        button = self.show()
        self.assertEqual(str(button.cget("state")), "disabled")
        self.assertEqual(str(button.cget("image")), str(self.panel._earth_offline_icon))
        button.invoke()
        self.places.request_action.assert_not_called()
        self.panel._online_mode.online = True
        self.panel._refresh_poi_action_buttons()
        self.assertEqual(str(button.cget("state")), "normal")
        self.assertEqual(str(button.cget("image")), str(self.panel._earth_icon))
        button.invoke()
        self.places.request_action.assert_called_once_with(self.poi, self.action)

    def test_replacing_popup_does_not_retarget_click_or_close_new_card_on_old_completion(self):
        """! @brief Verify that replacing popup does not retarget click or close new card on old
            completion.
        @param self Instance of EarthPoiControlTest.
        """
        old_button = self.show()
        old_button.invoke()
        new_action = PoiAction(
            PoiActionKind.OPEN_WEBSITE,
            "Explore in Google Earth",
            provider_id="google-earth-explore",
            uri="https://earth.google.com/web/search/43,-84",
        )
        new_poi = PointOfInterest(
            "other", "Other place", PoiCategory.OTHER, GeoPoint(0.75, -1.45), actions=(new_action,)
        )
        new_button = self.show(new_poi)
        self.assertFalse(old_button.winfo_exists())
        self.assertEqual(str(new_button.cget("state")), "disabled")
        self.places.poll_action_result.return_value = PlaceActionResult(7, "Opened Earth", True)
        poll_poi_launch_results(self.panel)
        self.assertTrue(new_button.winfo_exists())
        new_button.invoke()
        self.places.request_action.assert_called_with(new_poi, new_action)

    def test_hide_theme_and_close_leave_no_popup_or_globe(self):
        """! @brief Verify that hide theme and close leave no popup or globe.
        @param self Instance of EarthPoiControlTest.
        """
        button = self.show()
        self.panel.set_theme_bundle(self.panel._theme_bundle)
        self.root.update()
        self.assertFalse(button.winfo_exists())
        self.assertIsNone(self.panel._earth_button)
        button = self.show()
        self.panel.close_places()
        self.assertFalse(button.winfo_exists())
        self.panel.destroy()
        self.places.close.assert_called_once()

    def test_place_without_earth_action_has_no_globe(self):
        """! @brief Verify that place without earth action has no globe.
        @param self Instance of EarthPoiControlTest.
        """
        poi = PointOfInterest("unavailable", "Unavailable", PoiCategory.OTHER, GeoPoint(0, 0))
        self.assertIsNone(self.show(poi))

    def test_local_3d_button_remains_enabled_offline_and_launches_selected_place(self):
        """! @brief Verify that local 3d button remains enabled offline and launches selected
            place.
        @param self Instance of EarthPoiControlTest.
        """
        from dataclasses import replace

        action = PoiAction(PoiActionKind.EXPLORE_3D, "Offline 3D", provider_id="local-3d")
        selected = replace(self.poi, actions=self.poi.actions + (action,))
        self.panel._online_mode = Mock(online=False)
        self.show(selected)
        button = self.panel._local_3d_button
        self.assertEqual(str(self.panel._earth_button.cget("state")), "disabled")
        self.assertEqual(str(button.cget("state")), "normal")
        self.assertEqual(button.cget("text"), "3D Map")
        self.assertLessEqual(
            button.winfo_rootx() + button.winfo_width(),
            self.panel._poi_card.winfo_rootx() + self.panel._poi_card.winfo_width(),
        )
        button.invoke()
        self.places.request_action.assert_called_once_with(selected, action)
        self.assertEqual(str(button.cget("state")), "disabled")

    def test_unified_drawer_pages_fit_without_scrolling_or_resizing_map(self):
        """! @brief Verify that unified drawer pages fit without scrolling or resizing map.
        @param self Instance of EarthPoiControlTest.
        """
        from ui.navigation import MapControlsDrawerState

        self.root.geometry("580x260")
        self.root.update()
        host_id = self.panel.map_host_window_id
        original_size = self.panel.map_host_size
        self.panel.set_map_controls_drawer_state(MapControlsDrawerState(expanded=True))
        self.root.update()
        for name in ("camera", "layers", "terrain", "camera"):
            self.panel._show_map_controls_page(name)
            self.root.update()
            self.assertEqual(self.panel.map_host_window_id, host_id)
            self.assertEqual(self.panel.map_host_size, original_size)
            page = self.panel._map_control_pages[name]
            self.assertTrue(page.winfo_ismapped())
            self.assertEqual(page.winfo_height(), self.panel._map_controls_rail.winfo_height())

            def inspect(widget):
                self.assertNotIsInstance(widget, tk.Scrollbar)
                if isinstance(widget, tk.Canvas):
                    self.assertIs(widget.master, self.panel._map_controls)
                    self.assertFalse(widget.winfo_children())
                    self.assertFalse(widget.cget("scrollregion"))
                    self.assertFalse(widget.cget("xscrollcommand"))
                    self.assertFalse(widget.cget("yscrollcommand"))
                    self.assertTrue(widget.find_all())
                    for item in widget.find_all():
                        self.assertEqual(widget.type(item), "polygon")
                for child in widget.winfo_children():
                    inspect(child)

            inspect(self.panel._map_controls)
        self.panel.set_map_controls_drawer_state(MapControlsDrawerState(expanded=False))
        self.root.update()
        self.assertEqual(self.panel.map_host_size, original_size)


class Local3DOfflineRequestTest(unittest.TestCase):
    """! @brief Exercise local3 doffline request with isolated dependencies."""

    def test_local_3d_request_does_not_require_online_mode(self):
        """! @brief Verify that local 3d request does not require online mode.
        @param self Instance of Local3DOfflineRequestTest.
        """
        from apps.orcUi.frontend.tk.navigation_poi_actions import execute_poi_action

        panel = Mock(online_actions_allowed=False, _poi_launching=False)
        panel._places_handler.request_action.return_value = 1
        action = PoiAction(PoiActionKind.EXPLORE_3D, "Offline 3D", provider_id="local-3d")
        poi = PointOfInterest("local", "Place", PoiCategory.OTHER, GeoPoint(0.7, -1.4))
        execute_poi_action(panel, poi, action)
        panel._places_handler.request_action.assert_called_once_with(poi, action)
        self.assertTrue(panel._poi_launching)
