"""! @brief Route semantic map requests while retaining native map camera state."""

from collections.abc import Callable

from ui.navigation import MapRequestHandlerIf
from ui.navigation.poi_overlay_state import PoiOverlayState


class MapPlatformRequests(MapRequestHandlerIf):
    """! @brief Route semantic map requests to the selected renderer platform."""

    def __init__(
        self,
        native: MapRequestHandlerIf,
        send_earth,
        send_pois=lambda _state: None,
        *,
        replay_native: Callable[[], None] | None = None,
    ) -> None:
        """! @brief Bind native map requests to the optional Earth command sink.
        @param self Instance of MapPlatformRequests.
        @param native Native map runtime that owns the fallback renderer.
        @param send_earth Optional sink for forwarding Earth camera commands.
        @param send_pois Optional sink for complete semantic POI overlay snapshots.
        @param replay_native Optional replay of the native camera and retained vehicle position.
        """
        self._native = native
        self._send_earth = send_earth
        self._send_pois = send_pois
        self._replay_native = replay_native
        self._poi_state = PoiOverlayState()

    @property
    def camera_initialized(self):
        """! @brief Expose the native camera initialization flag with an unset fallback.
        @param self Instance of MapPlatformRequests.
        """
        return bool(getattr(self._native, "camera_initialized", False))

    @property
    def zoom_level(self):
        """! @brief Expose the native map zoom or its default level.
        @param self Instance of MapPlatformRequests.
        """
        return getattr(self._native, "zoom_level", 16.5)

    @property
    def pitch_rad(self):
        """! @brief Expose native map pitch in radians, defaulting to zero.
        @param self Instance of MapPlatformRequests.
        """
        return getattr(self._native, "pitch_rad", 0.0)

    @property
    def follow_enabled(self):
        """! @brief Expose native map follow state, defaulting to enabled.
        @param self Instance of MapPlatformRequests.
        """
        return getattr(self._native, "follow_enabled", True)

    def _request(self, name, *args, **kwargs):
        getattr(self._native, name)(*args, **kwargs)
        self._send_earth(name, args, kwargs)

    def request_follow(self, enabled):
        """! @brief Enable or disable automatic map following.
        @param self Instance of MapPlatformRequests.
        @param enabled True to follow the current position; False for manual camera control.
        """
        self._request("request_follow", enabled)

    def request_recenter(self):
        """! @brief Recenter the map on the latest known follow position.
        @param self Instance of MapPlatformRequests.
        """
        self._request("request_recenter")

    def request_center_on(self, position):
        """! @brief Center the map on a geographic position.
        @param self Instance of MapPlatformRequests.
        @param position Geographic position to place at the map center.
        """
        self._request("request_center_on", position)

    def request_pan(self, north_m, east_m):
        """! @brief Pan the map by geographic offsets.
        @param self Instance of MapPlatformRequests.
        @param north_m Northward offset in meters.
        @param east_m Eastward offset in meters.
        """
        self._request("request_pan", north_m, east_m)

    def request_pan_screen(self, right_px, up_px):
        """! @brief Request a camera pan in screen-relative pixels.
        @param self Instance of MapPlatformRequests.
        @param right_px Horizontal screen offset in pixels, positive to the right.
        @param up_px Vertical screen offset in pixels, positive upward.
        """
        self._request("request_pan_screen", right_px, up_px)

    def request_zoom(self, zoom_level):
        """! @brief Set the requested map zoom level.
        @param self Instance of MapPlatformRequests.
        @param zoom_level MapLibre-compatible zoom level.
        """
        self._request("request_zoom", zoom_level)

    def request_bearing(self, bearing_rad):
        """! @brief Set the requested map bearing.
        @param self Instance of MapPlatformRequests.
        @param bearing_rad Clockwise map bearing in radians.
        """
        self._request("request_bearing", bearing_rad)

    def request_pitch(self, pitch_rad):
        """! @brief Set the requested map camera pitch.
        @param self Instance of MapPlatformRequests.
        @param pitch_rad Camera pitch in radians.
        """
        self._request("request_pitch", pitch_rad)

    def request_poi_focus(self, category):
        """! @brief Highlight a semantic POI category or clear the focus.
        @param self Instance of MapPlatformRequests.
        @param category Semantic POI category to highlight, or None to clear focus.
        """
        self._native.request_poi_focus(category)
        self._poi_state = PoiOverlayState(
            self._poi_state.markers, self._poi_state.category, category
        )
        self._send_pois(self._poi_state)

    def request_poi_results(self, markers, category):
        """! @brief Replace the dynamic nearby-POI marker set without changing the camera.
        @param self Instance of MapPlatformRequests.
        @param markers Dynamic POI markers to present.
        @param category Semantic POI category represented by the markers.
        """
        self._native.request_poi_results(markers, category)
        self._poi_state = PoiOverlayState(
            tuple(markers), category, self._poi_state.focused_category
        )
        self._send_pois(self._poi_state)

    def refresh_renderer_state(self):
        """! @brief Preserve native presentation replay across the platform wrapper.
        @param self Instance of MapPlatformRequests.
        """
        if self._replay_native is not None:
            self._replay_native()
            return
        refresh = getattr(self._native, "refresh_renderer_state", None)
        if refresh is not None:
            refresh()

    def request_style(self, style_id):
        """! @brief Select the active map style.
        @param self Instance of MapPlatformRequests.
        @param style_id Identifier of the map style to activate.
        """
        self._native.request_style(style_id)
