"""Route shared navigation actions without coupling the views to runtimes."""

from collections.abc import Callable

from ui.navigation.android_app_catalog_if import AndroidAppCatalogRequestHandlerIf
from ui.navigation.map_platform_if import MapPlatform, MapPlatformControlIf
from ui.navigation.navigation_experience_if import NavigationExperience, NavigationExperienceState
from ui.navigation.navigation_view_if import NavigationViewState
from ui.navigation.poi_models import PoiCategory, PointOfInterest, TransitMode
from ui.navigation.waze_gesture_if import WazeGesture, WazeGestureRequestHandlerIf, WazeGestureState
from ui.navigation.waze_request_handler_if import WazeSessionState


class NavigationExperienceController:
    def __init__(
        self,
        *,
        platform: MapPlatformControlIf,
        navigation_state: Callable[[], NavigationViewState],
        open_map: Callable[[], None],
        open_waze: Callable[[], None],
        waze_state: Callable[[], WazeSessionState],
        waze_available: Callable[[], bool],
        saved_map: Callable[[str], None],
        saved_waze: Callable[[str], None],
        show_places: Callable[[], None],
        search_places: Callable[[PoiCategory, TransitMode], None],
        select_place: Callable[[PointOfInterest], None],
        clear_places: Callable[[], None],
        close_waze: Callable[[], None],
        select_platform: Callable[[MapPlatform], None] | None = None,
        gestures: WazeGestureRequestHandlerIf | None = None,
        app_catalog_factory: Callable[[], AndroidAppCatalogRequestHandlerIf | None] | None = None,
    ) -> None:
        self._platform = platform
        self._navigation_state = navigation_state
        self._open_map, self._open_waze = open_map, open_waze
        self._waze_state, self._waze_available = waze_state, waze_available
        self._saved_map, self._saved_waze = saved_map, saved_waze
        self._show_places, self._search_places = show_places, search_places
        self._select_place, self._clear_places = select_place, clear_places
        self._close_waze = close_waze
        self._select_platform = select_platform or platform.request_platform
        self._gestures = gestures
        self._app_catalog_factory = app_catalog_factory

    @property
    def state(self) -> NavigationExperienceState:
        platform = self._platform.state
        waze = self._waze_state()
        gestures = self._gestures.state if self._gestures is not None else WazeGestureState()
        selected = (
            NavigationExperience.WAZE
            if self._navigation_state().selected == "waze"
            else NavigationExperience.TERRAIN
            if platform.requested is MapPlatform.CESIUM
            else NavigationExperience.ROAD
        )
        return NavigationExperienceState(
            selected=selected,
            terrain_available=MapPlatform.CESIUM in platform.available_platforms,
            waze_available=self._waze_available(),
            waze_running=waze.active,
            busy=platform.busy or waze.launching or waze.closing,
            waze_loading=waze.launching,
            waze_gestures_available=gestures.available
            and selected is NavigationExperience.WAZE
            and waze.active,
            waze_gestures_supported=self._gestures is not None,
            waze_gesture_busy=gestures.busy,
            waze_gesture_status=gestures.status,
            android_app_catalog_available=self._app_catalog_factory is not None,
        )

    def request_experience(self, experience: NavigationExperience) -> None:
        if self.state.busy:
            return
        if experience is NavigationExperience.WAZE:
            if self.state.waze_available:
                self._open_waze()
            return
        if experience is NavigationExperience.TERRAIN and not self.state.terrain_available:
            return
        if self._navigation_state().selected == "waze":
            self._open_map()
        target = (
            MapPlatform.CESIUM
            if experience is NavigationExperience.TERRAIN
            else MapPlatform.MAPLIBRE
        )
        if self._platform.state.requested is not target:
            self._select_platform(target)

    def request_saved_destination(self, key: str) -> None:
        if key not in ("home", "work"):
            return
        (self._saved_waze if self.state.selected is NavigationExperience.WAZE else self._saved_map)(
            key
        )

    def request_places(self) -> None:
        if self._navigation_state().selected == "waze":
            self._open_map()
        self._show_places()

    def request_search_places(
        self, category: PoiCategory, transit: TransitMode = TransitMode.ALL
    ) -> None:
        if self._navigation_state().selected == "waze":
            self._open_map()
        self._search_places(category, transit)

    def request_select_place(self, place: PointOfInterest) -> None:
        self._select_place(place)

    def request_android_app_catalog(self) -> AndroidAppCatalogRequestHandlerIf | None:
        return self._app_catalog_factory() if self._app_catalog_factory is not None else None

    def request_clear_places(self) -> None:
        self._clear_places()

    def request_close_waze(self) -> None:
        self._close_waze()

    def request_waze_gesture(self, gesture: WazeGesture) -> None:
        state = self.state
        if state.waze_gestures_available and not state.busy and self._gestures is not None:
            self._gestures.request_gesture(gesture)
