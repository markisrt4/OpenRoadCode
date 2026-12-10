# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Widget behavior for contract-bound POI and saved destination controls."""

import logging
import tkinter as tk

from ui.navigation import MapMarker, MapMarkerKind
from ui.navigation.navigation_experience_if import (
    NavigationPlacesDrawerState,
    RetainedPlacesView,
)
from ui.navigation.poi_models import PoiAction, PoiCategory, PointOfInterest, TransitMode
from ui.navigation.route_types import TravelMode

from .navigation_panel_layout import show_poi_card
from .navigation_poi_actions import execute_poi_action, poll_poi_app_status, poll_poi_launch_results

_POI_SEARCH_SETTLE_MS = 750
_LOG = logging.getLogger("navigation.poi.ui")


class NavigationPlacesControls:
    """! @brief Present places results and emit semantic requests from navigation widgets."""

    def _destination_shortcut(self, shortcut: str) -> None:
        category = {
            "food": PoiCategory.FOOD,
            "gas": PoiCategory.FUEL,
            "grocery": PoiCategory.GROCERY,
        }.get(shortcut)
        if category is not None:
            self._start_poi_search(category)
            return
        self._clear_poi_search()
        favorite = self._places_handler.favorite(shortcut)
        if favorite is None:
            self._shortcut_status.set(f"{shortcut.title()} location not configured")
            controls = self.__dict__.get("_experience_controls")
            if controls is not None:
                controls.show_drawer("places")
                controls.set_places_state(
                    NavigationPlacesDrawerState(status=self._shortcut_status.get())
                )
            self.after(2500, lambda: self._shortcut_status.set(""))
            return
        self._show_poi_card(
            PointOfInterest(
                favorite.favorite_id,
                favorite.name,
                PoiCategory.OTHER,
                favorite.position,
                source_class="saved-destination",
                address=favorite.address,
            )
        )

    def retain_places(self) -> RetainedPlacesView | None:
        """Capture the active category and results before hiding Navigation."""
        controls = self.__dict__.get("_experience_controls")
        if self._active_poi_search is None or controls is None:
            return None
        category, transit = self._active_poi_search
        return RetainedPlacesView(
            category,
            transit,
            self._active_poi_render_category,
            controls.places_state,
            controls.places_visible,
        )

    def restore_places(self, state: RetainedPlacesView) -> None:
        """Restore results without clearing the retained renderer markers."""
        controls = self.__dict__.get("_experience_controls")
        self._active_poi_search = (state.category, state.transit)
        self._active_poi_render_category = state.render_category
        self._shortcut_status.set(state.drawer_state.status)
        if controls is not None:
            controls.set_places_state(state.drawer_state)
            if state.drawer_open:
                controls.show_drawer("places")
        if not state.drawer_state.places:
            self._schedule_active_poi_refresh()

    def _clear_poi_search(self) -> None:
        """Clear the active POI search and remove its rendered markers."""
        if self._poi_search_after_id is not None:
            try:
                self.after_cancel(self._poi_search_after_id)
            except tk.TclError:
                pass
            self._poi_search_after_id = None

        self._places_handler.clear()
        self._request_handler.request_poi_focus(None)
        self._active_poi_render_category = ""
        self._active_poi_search = None
        self._request_handler.request_poi_results((), "")
        self._shortcut_status.set("")
        controls = self.__dict__.get("_experience_controls")
        if controls is not None:
            controls.set_places_state(NavigationPlacesDrawerState())

        if self._poi_card is not None and self._poi_card.winfo_exists():
            self._poi_card.destroy()
        self._poi_card = None

    def _start_poi_search(
        self, category: PoiCategory, transit_mode: TransitMode = TransitMode.ALL
    ) -> None:
        if not bool(getattr(self._request_handler, "camera_initialized", False)):
            self._shortcut_status.set("Position unavailable — nearby search needs a GPS fix")
            controls = self.__dict__.get("_experience_controls")
            if controls is not None:
                controls.set_places_state(
                    NavigationPlacesDrawerState(status=self._shortcut_status.get())
                )
            return
        if self._poi_search_after_id is not None:
            try:
                self.after_cancel(self._poi_search_after_id)
            except tk.TclError:
                pass
            self._poi_search_after_id = None
        category_name = category.name.casefold()
        self._places_handler.clear()
        self._request_handler.request_poi_focus(None)
        self._active_poi_render_category = _poi_render_category(category, transit_mode)
        self._active_poi_search = (category, transit_mode)
        self._request_handler.request_poi_results((), self._active_poi_render_category)
        detail = (
            transit_mode.name.replace("_", " ").casefold()
            if category is PoiCategory.TRANSIT and transit_mode is not TransitMode.ALL
            else category_name
        )
        self._shortcut_status.set(f"Loading nearby {detail}…")
        controls = self.__dict__.get("_experience_controls")
        if controls is not None:
            controls.set_places_state(
                NavigationPlacesDrawerState(status=self._shortcut_status.get())
            )
        self._poi_search_after_id = self.after(
            _POI_SEARCH_SETTLE_MS, lambda: self._issue_poi_search(category, transit_mode)
        )

    def _schedule_active_poi_refresh(self) -> None:
        """Debounce a viewport refresh while a POI category remains active."""
        if self._active_poi_search is None:
            return
        if self._poi_search_after_id is not None:
            try:
                self.after_cancel(self._poi_search_after_id)
            except tk.TclError:
                pass
        category, transit_mode = self._active_poi_search
        self._poi_search_after_id = self.after(
            _POI_SEARCH_SETTLE_MS, lambda: self._issue_poi_search(category, transit_mode)
        )

    def _issue_poi_search(
        self, category: PoiCategory, transit_mode: TransitMode = TransitMode.ALL
    ) -> None:
        self._poi_search_after_id = None
        if self._places_closed:
            return
        detail = (
            transit_mode.name.replace("_", " ").casefold()
            if category is PoiCategory.TRANSIT and transit_mode is not TransitMode.ALL
            else category.name.casefold()
        )
        self._shortcut_status.set(f"Searching nearby {detail}…")
        self._places_handler.search(category, transit_mode)

    def _poll_poi_events(self) -> None:
        self._poi_poll_after_id = None
        if self._closed or self._places_closed:
            return
        try:
            self._poll_poi_events_once()
            self._poi_poll_error = None
        except (RuntimeError, ValueError, tk.TclError) as error:
            key = (type(error).__name__, str(error))
            if getattr(self, "_poi_poll_error", None) != key:
                _LOG.exception("POI event polling failed; retrying on the next tick")
            self._poi_poll_error = key
            self._shortcut_status.set("Could not open place details. Tap the place again.")
        finally:
            if not self._closed and not self._places_closed and self.winfo_exists():
                self._poi_poll_after_id = self.after(100, self._poll_poi_events)

    def _poll_poi_events_once(self) -> None:
        poll_poi_launch_results(self)
        poll_poi_app_status(self)
        self._sync_renderer_camera()
        if self._places_handler.poll_camera_interaction():
            # Native mouse/touch gestures happen inside MapLibre, bypassing the
            # Python request handler. Suspend GPS follow so it cannot immediately
            # overwrite the user's manually chosen viewport before the debounced
            # POI refresh asks the renderer for its new bounds.
            self.set_follow_enabled(False)
            self._request_handler.request_follow(False)
            self._schedule_active_poi_refresh()
        result = self._places_handler.poll_search_result()
        if result is not None:
            markers = tuple(
                MapMarker(
                    marker_id=poi.poi_id,
                    position=poi.position,
                    kind=MapMarkerKind.SEARCH_RESULT,
                    label=poi.name,
                    icon_id=poi.icon_id,
                )
                for poi in result.pois
            )
            self._request_handler.request_poi_results(markers, self._active_poi_render_category)
            if result.error:
                self._shortcut_status.set(result.error)
            elif result.count > 0:
                noun = result.category.name.casefold()
                suffix = "s" if result.count != 1 else ""
                self._shortcut_status.set(f"{result.count} {noun} result{suffix}")
            else:
                self._shortcut_status.set(f"No {result.category.name.casefold()} results nearby")
            controls = self.__dict__.get("_experience_controls")
            if controls is not None:
                controls.set_places_state(
                    NavigationPlacesDrawerState(result.pois, self._shortcut_status.get())
                )
        poi = self._places_handler.poll_selected()
        if poi is not None:
            _LOG.debug("POI selection reached popup presentation: %s", poi.name)
            print(f"[orcUi] showing POI business popup for {poi.name!r}")
            self._show_poi_card(poi)

    def request_show_place(self, place: PointOfInterest) -> None:
        """Center the map on a selected search result and open its place card."""
        self._request_handler.request_center_on(place.position)
        self._show_poi_card(place)

    def _show_poi_card(self, poi: PointOfInterest) -> None:
        show_poi_card(self, poi)

    def _navigate_to_poi(self, poi: PointOfInterest) -> None:
        try:
            self._route_request_handler.request_start_route(
                poi.position,
                TravelMode.AUTO,
            )
            self._route_active = True
            self._simulation_active = False
            self._update_simulation_button()
            self._shortcut_status.set(f"Routing to {poi.name}")
        except Exception as exc:
            self._shortcut_status.set(f"Route failed: {exc}")
        if self._poi_card is not None and self._poi_card.winfo_exists():
            self._poi_card.destroy()

    @property
    def online_actions_allowed(self) -> bool:
        """! @brief Read the policy governing online actions for places.
        @param self Instance of NavigationPlacesControls.
        @return The policy governing online actions for places.
        """
        return self._online_mode is None or self._online_mode.online

    def _navigate_to_poi_with_waze(self, poi: PointOfInterest) -> None:
        if self._waze_handler is None or not self.online_actions_allowed:
            return
        if self._poi_card is not None and self._poi_card.winfo_exists():
            self._poi_card.destroy()
        self._waze_handler.request_navigate_waze(poi.position)

    def _refresh_poi_action_buttons(self) -> None:
        indicator = self.__dict__.get("_poi_app_indicator")
        if indicator is not None and indicator.winfo_exists():
            indicator.set_enabled(self.online_actions_allowed and not self._poi_launching)
        waze = self.__dict__.get("_waze_button")
        if waze is not None and waze.winfo_exists():
            waze.configure(state=tk.NORMAL if self.online_actions_allowed else tk.DISABLED)
        local_button = self.__dict__.get("_local_3d_button")
        if local_button is not None and local_button.winfo_exists():
            local_button.configure(state=tk.DISABLED if self._poi_launching else tk.NORMAL)
        if self._earth_button is not None and self._earth_button.winfo_exists():
            enabled = self.online_actions_allowed and not self._poi_launching
            self._earth_button.configure(state=tk.NORMAL if enabled else tk.DISABLED)
            icon = self.__dict__.get("_earth_icon")
            if icon is not None:
                self._earth_button.configure(image=icon if enabled else self._earth_offline_icon)
        for button in self._poi_action_buttons:
            if button.winfo_exists():
                button.configure(
                    state=tk.NORMAL
                    if self.online_actions_allowed and not self._poi_launching
                    else tk.DISABLED
                )

    def _execute_poi_action(self, poi: PointOfInterest, action: PoiAction) -> None:
        execute_poi_action(self, poi, action)


def _poi_render_category(category: PoiCategory, transit_mode: TransitMode) -> str:
    if category is not PoiCategory.TRANSIT:
        return category.name.casefold()
    if transit_mode is TransitMode.BUS:
        return "bus"
    if transit_mode is TransitMode.RAIL:
        return "rail"
    if transit_mode is TransitMode.TRAM_SUBWAY:
        return "tram-subway"
    return "transit"
