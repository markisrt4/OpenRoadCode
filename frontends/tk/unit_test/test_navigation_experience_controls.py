"""Real geometry and lifecycle checks for drawers beside native viewer hosts."""

import os
import tkinter as tk
from dataclasses import replace
from unittest.mock import Mock

import pytest

from apps.orcUi.theme_runtime import theme_bundle
from frontends.tk.navigation_experience_controls import NavigationExperienceControls
from ui.navigation import GeoPoint
from ui.navigation.navigation_experience_if import (
    NavigationExperience,
    NavigationExperienceState,
    NavigationPlacesDrawerState,
)
from ui.navigation.poi_models import PoiCategory, PointOfInterest
from ui.theme import ThemeMode


@pytest.fixture
def layout():
    if not os.environ.get("DISPLAY"):
        pytest.skip("real X11 display required")
    root = tk.Tk()
    root.geometry("1000x600")
    root.columnconfigure(0, weight=1)
    root.rowconfigure(1, weight=1)
    viewer = tk.Frame(root)
    viewer.grid(row=1, column=0, sticky="nsew")
    handler = Mock(state=NavigationExperienceState(terrain_available=True, waze_available=True))
    bar = NavigationExperienceControls(
        root,
        drawer_parent=root,
        drawer_row=1,
        drawer_column=1,
        handler=handler,
        theme=theme_bundle(ThemeMode.DARK),
    )
    bar.grid(row=0, column=0, columnspan=2, sticky="ew")
    root.update()
    yield root, viewer, bar, handler
    root.destroy()


def test_drawer_overlays_viewport_without_resizing(layout):
    root, viewer, bar, _ = layout
    full_width = viewer.winfo_width()
    bar.show_drawer("views")
    root.update()
    assert viewer.winfo_width() == full_width
    assert bar._drawer.winfo_ismapped()
    assert viewer.winfo_rootx() <= bar._drawer.winfo_rootx()
    assert (
        bar._drawer.winfo_rootx() + bar._drawer.winfo_width() <= viewer.winfo_rootx() + full_width
    )
    assert bar.views_button.cget("text") == "Views · Road Map"
    assert bar._cards[NavigationExperience.ROAD].cget("text").startswith("✓  Road Map\n")
    assert bar._cards[NavigationExperience.TERRAIN].cget("text").startswith("3D Terrain\n")
    assert bar._previews[NavigationExperience.ROAD].height() == 50
    assert bar._cards[NavigationExperience.ROAD].cget("bg") == bar._rail_ui.control_active
    assert bar._cards[NavigationExperience.WAZE].winfo_ismapped()
    bar.show_drawer("places")
    root.update()
    assert not bar._views.winfo_ismapped()
    assert bar._places.winfo_ismapped()
    assert bar._drawer.winfo_rootx() == viewer.winfo_rootx()
    assert viewer.winfo_width() == full_width
    bar.close_drawer()
    root.update()
    assert viewer.winfo_width() == full_width


def test_selection_closes_drawer_and_results_emit_semantic_requests(layout):
    root, _, bar, handler = layout
    bar.show_drawer("views")
    bar._cards[NavigationExperience.WAZE].invoke()
    handler.request_experience.assert_called_once_with(NavigationExperience.WAZE)
    assert bar._drawer_kind is None
    place = PointOfInterest("1", "Panera Bread", PoiCategory.FOOD, GeoPoint(0.7, -1.4))
    bar.set_places_state(NavigationPlacesDrawerState((place,), "1 result"))
    bar.show_drawer("places")
    root.update()
    bar._results.winfo_children()[0].invoke()
    handler.request_select_place.assert_called_once_with(place)


def test_compact_results_rail_can_return_to_the_category_rail(layout):
    root, _, bar, _ = layout
    root.geometry("730x520")
    root.update()
    place = PointOfInterest(
        "1", "Panera Bread", PoiCategory.FOOD, GeoPoint(0.7, -1.4), distance_m=1200
    )
    bar.show_drawer("places")
    bar.set_places_state(NavigationPlacesDrawerState((place,), "1 result"))
    root.update()
    assert bar._results_rail.winfo_ismapped()
    assert bar._results_rail.winfo_rootx() == bar._drawer.winfo_rootx()
    assert "0.7 mi away" in bar._results.winfo_children()[0].cget("text")
    bar._hide_results()
    root.update()
    assert not bar._results_rail.winfo_ismapped()
    assert bar._places.winfo_ismapped()


def test_home_and_work_keep_their_direct_shortcuts(layout):
    _, _, bar, handler = layout
    toolbar = bar.places_button.master
    buttons = {
        widget.cget("text"): widget
        for widget in toolbar.winfo_children()
        if isinstance(widget, tk.Button)
    }
    for label, destination in (("⌂ Home", "home"), ("▣ Work", "work")):
        buttons[label].invoke()
        handler.request_saved_destination.assert_called_with(destination)
        assert bar._drawer_kind is None
        assert buttons[label].cget("font") == bar.views_button.cget("font")
    handler.request_places.assert_not_called()


def test_destroy_cancels_poll_and_releases_sibling_drawer(layout):
    root, _, bar, _ = layout
    bar.show_drawer("views")
    drawer = str(bar._drawer)
    job = bar._poll_job
    bar.destroy()
    root.update()
    assert not root.tk.call("winfo", "exists", drawer)
    assert job not in root.tk.call("after", "info")


def test_unavailable_and_busy_states_disable_cards_and_show_running_session(layout):
    _, _, bar, handler = layout
    handler.state = replace(handler.state, waze_running=True, terrain_available=False)
    bar.after_cancel(bar._poll_job)
    bar._poll()
    assert "Resume" in bar._cards[NavigationExperience.WAZE].cget("text")
    assert bar._cards[NavigationExperience.TERRAIN].cget("state") == "disabled"
    handler.state = replace(handler.state, busy=True)
    bar.after_cancel(bar._poll_job)
    bar._poll()
    assert all(button.cget("state") == "disabled" for button in bar._cards.values())


def test_compact_layout_keeps_toolbar_and_drawer_close_reachable(layout):
    root, viewer, bar, _ = layout
    root.geometry("522x240")
    root.update()
    bar.show_drawer("views")
    root.update()
    assert bar._previews[NavigationExperience.ROAD].height() == 40
    assert viewer.winfo_width() >= 200
    assert bar.views_button.winfo_ismapped()
    assert (
        bar.places_button.winfo_rootx() + bar.places_button.winfo_width()
        <= bar.views_button.winfo_rootx()
    )
    assert (
        bar._drawer.winfo_rootx() + bar._drawer.winfo_width()
        <= root.winfo_rootx() + root.winfo_width()
    )
    assert bar._canvas.bbox("all")[3] > bar._canvas.winfo_height()


def test_theme_change_keeps_drawer_and_selection_without_relaunch_requests(layout):
    root, _, bar, handler = layout
    bar.show_drawer("views")
    bar.set_theme(theme_bundle(ThemeMode.LIGHT))
    root.update()
    assert bar._drawer_kind == "views"
    assert bar.views_button.cget("bg") == theme_bundle(ThemeMode.LIGHT).ui.control_background
    handler.request_experience.assert_not_called()


def test_loading_label_covers_launch_and_native_attachment_then_disappears(layout):
    root, _, bar, handler = layout
    handler.state = replace(handler.state, waze_loading=True, busy=True)
    bar.after_cancel(bar._poll_job)
    bar._poll()
    root.update()
    assert bar._loading_label.winfo_ismapped()
    assert bar._loading_label.cget("text") == "Loading Waze…"
    bar.set_surface_loading(True)
    handler.state = replace(handler.state, waze_loading=False, busy=False)
    bar.after_cancel(bar._poll_job)
    bar._poll()
    root.update()
    assert bar._loading_label.winfo_ismapped()
    bar.set_surface_loading(False)
    root.update()
    assert not bar._loading_label.winfo_ismapped()
    handler.request_experience.assert_not_called()


def test_waze_controls_emit_gestures_disable_while_busy_and_share_the_drawer(layout):
    from ui.navigation.waze_gesture_if import WazeGesture

    root, _, bar, handler = layout
    handler.state = replace(
        handler.state,
        selected=NavigationExperience.WAZE,
        waze_gestures_supported=True,
        waze_gestures_available=True,
    )
    bar.after_cancel(bar._poll_job)
    bar._poll()
    root.update()
    assert bar.gestures_button.winfo_ismapped()
    assert (
        bar.gestures_button.winfo_rooty()
        >= bar.views_button.winfo_rooty() + bar.views_button.winfo_height()
    )
    bar.gestures_button.invoke()
    root.update()
    assert bar._gestures.winfo_ismapped() and not bar._views.winfo_ismapped()
    bar._gesture_buttons[WazeGesture.PAN_UP].invoke()
    handler.request_waze_gesture.assert_called_once_with(WazeGesture.PAN_UP)
    handler.state = replace(handler.state, waze_gesture_busy=True)
    bar.after_cancel(bar._poll_job)
    bar._poll()
    bar._gesture_buttons[WazeGesture.PAN_UP].invoke()
    assert handler.request_waze_gesture.call_count == 1
    bar.views_button.invoke()
    root.update()
    assert bar._views.winfo_ismapped() and not bar._gestures.winfo_ismapped()


def test_weather_controls_stay_in_toolbar_and_drawer_uses_swipe(layout):
    from types import SimpleNamespace

    root, _, bar, handler = layout
    assert bar.overlay_frame.master is bar.views_button.master.master
    root.geometry("522x240")
    bar.show_drawer("views")
    root.update()
    assert not any(isinstance(child, tk.Scrollbar) for child in bar._drawer.winfo_children())
    card = bar._cards[NavigationExperience.ROAD]
    bar._scroll_press(SimpleNamespace(y_root=200))
    assert bar._scroll_drag(SimpleNamespace(y_root=100)) == "break"
    assert bar._canvas.yview()[0] > 0
    assert bar._scroll_release(SimpleNamespace(widget=card)) == "break"
    handler.request_experience.assert_not_called()


@pytest.mark.parametrize("size", ["1280x720", "800x480"])
def test_weather_group_sits_between_places_and_views(layout, size):
    root, _, bar, _ = layout
    root.geometry(size)
    for label in ("Weather", "Radar Off", "Timeline"):
        tk.Button(bar.overlay_frame, text=label).pack(side=tk.LEFT)
    root.update()
    group = bar.overlay_frame
    assert bar.places_button.winfo_rootx() + bar.places_button.winfo_width() < group.winfo_rootx()
    assert group.winfo_rootx() + group.winfo_width() < bar.views_button.winfo_rootx()


def test_close_waze_only_appears_for_retained_session(layout):
    root, _, bar, handler = layout
    bar.show_drawer("views")
    root.update()
    assert not bar._close_waze_button.winfo_ismapped()
    handler.state = replace(handler.state, waze_running=True)
    bar.after_cancel(bar._poll_job)
    bar._poll()
    root.update()
    assert bar._close_waze_button.winfo_ismapped()
    handler.state = replace(handler.state, waze_running=False)
    bar.after_cancel(bar._poll_job)
    bar._poll()
    root.update()
    assert not bar._close_waze_button.winfo_ismapped()


def test_app_rail_shares_places_bounds_and_closes_with_places(layout):
    root, _, bar, handler = layout
    handler.request_android_app_catalog.return_value = Mock()
    root.geometry("1250x620")
    root.update()
    bar.show_drawer("places")
    bar._show_app_rail()
    root.update()
    app_rail = bar._app_rail
    assert app_rail.winfo_height() == bar._drawer.winfo_height()
    assert app_rail.winfo_width() == bar._drawer.winfo_width()
    assert app_rail.winfo_rootx() == bar._drawer.winfo_rootx() + bar._drawer.winfo_width()
    bar.close_drawer()
    assert not app_rail.winfo_exists()
