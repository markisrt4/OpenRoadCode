# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Construct backend resources for contract-bound navigation places views."""

from collections.abc import Callable
from weakref import WeakSet

from apps.launchers.android_app_launcher import AndroidAppLauncher
from apps.launchers.cesium_poi_actions import CesiumPoiActions
from apps.launchers.earth_exploration_actions import EarthExplorationActions
from controllers.navigation.map_favorites import MapFavorites
from controllers.poi.android_poi_action_executor import AndroidPoiActionExecutor
from controllers.poi.navigation_places_controller import NavigationPlacesController
from controllers.poi.poi_action_executor_if import PoiActionExecutorIf
from controllers.poi.poi_search_controller import PoiSearchController
from controllers.poi.poi_search_controller_if import PoiSearchControllerIf
from controllers.poi.poi_selection_cache import PoiSelectionCache
from ui.navigation.navigation_places_request_handler_if import NavigationPlacesFactoryIf


class NavigationPlacesFactory(NavigationPlacesFactoryIf):
    """! @brief Share durable dependencies and track transient sessions for shutdown."""

    def __init__(
        self,
        *,
        favorites: MapFavorites | None = None,
        actions: PoiActionExecutorIf | None = None,
        search_factory: Callable[[], PoiSearchControllerIf] | None = None,
        online_allowed: Callable[[], bool] = lambda: True,
        camera_observer=None,
        embedded_explore=None,
        android_app_view=None,
        installed_apps=None,
        viewport_search_enabled=lambda: True,
        marker_selection_source=None,
        navigation_revision: Callable[[], int] = lambda: 0,
        waydroid_enabled: bool = True,
    ):
        """! @brief Select durable map-place dependencies and initialize session ownership.
        @param self Instance of NavigationPlacesFactory.
        @param favorites Store for saved place data and user shortcuts.
        @param actions Optional executor for place actions. Composition builds the host executor
            when omitted.
        @param search_factory Factory creating a session-owned place search controller.
        @param online_allowed Predicate for whether online operations are currently permitted.
        @param camera_observer Source for observing native map viewport state.
        @param embedded_explore Optional callback requesting embedded destination exploration.
        @param android_app_view Presentation request contract for the Android app surface.
        @param installed_apps Provider describing which Android app packages are available.
        @param viewport_search_enabled Whether the mounted map supports viewport-scoped place
            searches.
        @param marker_selection_source Provider of semantic marker selections from a renderer.
        """
        self._favorites = favorites if favorites is not None else MapFavorites()
        platform_actions = (
            AndroidPoiActionExecutor(
                AndroidAppLauncher(
                    app_view=android_app_view,
                    installed_apps=installed_apps,
                    navigation_revision=navigation_revision,
                    waydroid_enabled=waydroid_enabled,
                )
            )
            if actions is None
            else None
        )
        self._app_availability = (
            platform_actions.app_availability if platform_actions is not None else None
        )
        self._owned_3d = (
            None
            if actions is not None
            else CesiumPoiActions(
                EarthExplorationActions(platform_actions), embedded_explore=embedded_explore
            )
        )
        self._actions = actions if actions is not None else self._owned_3d
        self._selection_cache = PoiSelectionCache()
        self._search_factory = (
            search_factory
            if search_factory is not None
            else (
                lambda: PoiSearchController(
                    selection_cache=self._selection_cache,
                    viewport_search_enabled=viewport_search_enabled,
                    marker_selection_source=marker_selection_source,
                )
            )
        )
        self._sessions = WeakSet()
        self._closed = False
        self._online_allowed = online_allowed
        self._camera_observer = camera_observer

    def create(self) -> NavigationPlacesController:
        """! @brief Create a fresh contract-bound session.
        @param self Instance of NavigationPlacesFactory.
        @return Places handler owned by the mounted view lifecycle.
        @exception RuntimeError The factory has already closed.
        """
        if self._closed:
            raise RuntimeError("Navigation places factory is closed")
        # Match the previous per-mount store construction: pick up saved-place edits.
        self._favorites.load()
        session = NavigationPlacesController(
            self._search_factory(),
            self._favorites,
            self._actions,
            online_allowed=self._online_allowed,
            camera_observer=self._camera_observer,
            app_availability=self._app_availability,
            local_3d_action=self._owned_3d.action_for if self._owned_3d is not None else None,
        )
        self._sessions.add(session)
        return session

    def close(self) -> None:
        """! @brief Close every surviving session even when one cleanup fails.
        @param self Instance of NavigationPlacesFactory.
        @exception Exception The first session cleanup error is propagated after remaining cleanup attempts.
        """
        if self._closed:
            return
        self._closed = True
        error = None
        for session in list(self._sessions):
            try:
                session.close()
            except Exception as caught:
                error = error or caught
        self._sessions.clear()
        self._selection_cache.pois = ()
        if self._owned_3d is not None:
            try:
                self._owned_3d.close()
            except Exception as caught:
                error = error or caught
        if error is not None:
            raise error
