"""! @brief Renderer-neutral POI requests update native and optional secondary maps."""

from unittest.mock import Mock

from apps.orcUi.map_platform_requests import MapPlatformRequests
from ui.navigation import GeoPoint, MapMarker, MapMarkerKind, MapRequestHandlerIf


def test_poi_results_are_forwarded_as_complete_immutable_overlay():
    """! @brief Verify that POI results are forwarded as complete immutable overlay."""
    native = Mock(spec=MapRequestHandlerIf)
    native.camera_initialized = True
    secondary = Mock()
    requests = MapPlatformRequests(native, Mock(), secondary)
    marker = MapMarker("one", GeoPoint(0.7, -1.4), MapMarkerKind.SEARCH_RESULT, "Cafe")
    requests.request_poi_results((marker,), "food")

    native.request_poi_results.assert_called_once_with((marker,), "food")
    state = secondary.call_args.args[0]
    assert state.markers == (marker,) and state.category == "food"
    assert requests.camera_initialized


def test_clearing_focus_and_results_replaces_secondary_state():
    """! @brief Verify that clearing focus and results replaces secondary state."""
    native, secondary = Mock(spec=MapRequestHandlerIf), Mock()
    requests = MapPlatformRequests(native, Mock(), secondary)
    requests.request_poi_focus("fuel")
    requests.request_poi_results((), "")
    requests.request_poi_focus(None)
    state = secondary.call_args.args[0]
    assert state.markers == () and state.category == "" and state.focused_category is None


def test_secondary_overlay_requests_preserve_native_camera_state_on_remount():
    """! @brief Verify that secondary overlay requests preserve native camera state on remount."""
    from types import SimpleNamespace

    native = SimpleNamespace(
        camera_initialized=True, zoom_level=18.0, pitch_rad=0.4, follow_enabled=False
    )
    requests = MapPlatformRequests(native, Mock())
    assert requests.camera_initialized
    assert requests.zoom_level == 18.0
    assert requests.pitch_rad == 0.4
    assert requests.follow_enabled is False
    native.zoom_level = 19.0
    assert requests.zoom_level == 19.0


def test_native_camera_refresh_reaches_original_handler_after_platform_wrapping():
    """! @brief Verify that native camera refresh reaches original handler after platform wrapping."""
    native, secondary = Mock(), Mock()
    requests = MapPlatformRequests(native, secondary)
    requests.refresh_renderer_state()
    native.refresh_renderer_state.assert_called_once_with()
    secondary.assert_not_called()


def test_native_refresh_uses_complete_presentation_replay_when_supplied():
    """! @brief Replay the retained camera and vehicle together when refreshing Navigation."""
    native, secondary, replay = Mock(), Mock(), Mock()
    requests = MapPlatformRequests(native, secondary, replay_native=replay)

    requests.refresh_renderer_state()

    replay.assert_called_once_with()
    native.refresh_renderer_state.assert_not_called()
    secondary.assert_not_called()


def test_native_zoom_and_pan_reach_original_handler():
    """! @brief Verify that native zoom and pan reach original handler."""
    native, secondary = Mock(spec=MapRequestHandlerIf), Mock()
    requests = MapPlatformRequests(native, secondary)
    requests.request_zoom(5.5)
    requests.request_pan_screen(right_px=120, up_px=-60)
    native.request_zoom.assert_called_once_with(5.5)
    native.request_pan_screen.assert_called_once_with(120, -60)


def test_map_controls_release_aircraft_camera_except_when_zooming() -> None:
    native = Mock()
    camera = Mock()
    requests = MapPlatformRequests(native, Mock(), on_camera_takeover=camera)
    requests.request_zoom(12)
    camera.assert_not_called()
    requests.request_recenter()
    requests.request_center_on(GeoPoint(0, 0))
    requests.request_pan_screen(20, 30)
    requests.request_follow(True)
    assert camera.call_count == 4
    native.request_follow.assert_called_once_with(True)
