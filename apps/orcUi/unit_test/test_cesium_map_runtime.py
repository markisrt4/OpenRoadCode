"""! @brief Embedded-map lifecycle, fallback, resizing and stale startup behavior."""

import threading
from unittest.mock import Mock

import pytest

from apps.orcUi.cesium_map_runtime import CesiumMapRuntime
from ui.navigation import GeoPoint, MapMarker, MapMarkerKind
from ui.navigation.cesium_viewer_state import CesiumViewerState
from ui.navigation.map_platform_if import MapPlatform
from ui.navigation.map_runtime_if import MapRuntimeState
from ui.navigation.poi_overlay_state import PoiOverlayState
from ui.navigation.route_overlay_state import RouteOverlayState
from ui.navigation.virtual_flight_if import FlightAction, FlightView


@pytest.fixture
def mounted():
    """! @brief Mount the Cesium runtime with fake native and Earth renderers."""
    native, viewer = Mock(), Mock()
    viewer.tick.return_value = True
    runtime = CesiumMapRuntime(native, viewer)
    runtime.resize(700, 300, 999)
    runtime.launch(100)
    yield runtime, native, viewer
    runtime.close()


def flush(runtime):
    """! @brief Drain pending UI work so the test can observe deferred changes.
    @param runtime Map runtime whose deferred work the test drives.
    """
    runtime._worker.submit(lambda: None).result(timeout=3)


def test_native_renderer_failure_stays_visible_until_successful_retry(mounted):
    """! @brief Verify that native renderer failure stays visible until successful retry.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, _ = mounted
    native.state = MapRuntimeState(error="Required map library is incompatible")
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    assert runtime.state.error == "Required map library is incompatible"
    assert "Map unavailable" in runtime.state.status
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    assert runtime.state.error
    runtime.request_retry()
    flush(runtime)
    native.state = MapRuntimeState(running=True)
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    assert not runtime.state.error
    native.launch.assert_called_with(100)


def test_native_start_exception_becomes_visible_error_instead_of_blank_map(mounted):
    """! @brief Verify that native start exception becomes visible error instead of blank map.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, _ = mounted
    native.launch.side_effect = OSError("renderer missing")
    runtime.request_retry()
    flush(runtime)
    assert runtime.state.error == "renderer missing"


def explore(runtime):
    """! @brief Request an Earth exploration view on the mounted map runtime.
    @param runtime Map runtime whose deferred work the test drives.
    """
    runtime.request_explore(CesiumViewerState(GeoPoint(0.7, -1.4), label="Place"))
    flush(runtime)


def test_selected_place_is_embedded_and_switching_back_restores_native(mounted):
    """! @brief Verify that selected place is embedded and switching back restores native.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    explore(runtime)
    assert runtime.state.active is MapPlatform.CESIUM
    assert runtime.state.available_platforms == (MapPlatform.MAPLIBRE, MapPlatform.CESIUM)
    state, host, size, current = viewer.open.call_args.args
    assert state.label == "Place" and host == 100 and size == (700, 300) and current()
    native.stop.assert_called_once()
    runtime.request_platform(MapPlatform.MAPLIBRE)
    flush(runtime)
    assert runtime.state.active is MapPlatform.MAPLIBRE
    native.launch.assert_called_with(100)


def test_return_button_restores_map_and_resizes_on_worker(mounted):
    """! @brief Verify that return button restores map and resizes on worker.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    explore(runtime)
    runtime.resize(500, 250, 999)
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    viewer.tick.assert_called_with((500, 250))
    viewer.tick.return_value = False
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    assert runtime.state.active is MapPlatform.MAPLIBRE
    native.launch.assert_called_with(100)


def test_startup_failure_is_visible_and_restores_native(mounted):
    """! @brief Verify that startup failure is visible and restores native.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    viewer.open.side_effect = RuntimeError("no xdotool")
    explore(runtime)
    assert not runtime.state.busy
    assert runtime.state.active is MapPlatform.MAPLIBRE
    assert "no xdotool" in runtime.state.status
    native.launch.assert_called_with(100)


def test_stop_cancels_pending_startup_before_destroying_host(mounted):
    """! @brief Verify that stop cancels pending startup before destroying host.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    entered, release = threading.Event(), threading.Event()
    cancelled = []

    def opening(state, host, size, current):
        entered.set()
        assert release.wait(3)
        cancelled.append(not current())

    viewer.open.side_effect = opening
    runtime.request_platform(MapPlatform.CESIUM)
    assert entered.wait(3)
    stopped = threading.Event()
    thread = threading.Thread(target=lambda: (runtime.stop(), stopped.set()))
    thread.start()
    try:
        # A worker barrier ensures stop invalidated this generation before cleanup.
        for _ in range(100):
            if runtime._host is None:
                break
            threading.Event().wait(0.001)
        release.set()
        assert stopped.wait(3)
        assert cancelled == [True]
        assert runtime.state.active is MapPlatform.MAPLIBRE
        assert runtime._host is None
    finally:
        release.set()
        thread.join(3)


def test_switch_during_startup_discards_stale_completion(mounted):
    """! @brief Verify that switch during startup discards stale completion.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    entered, release = threading.Event(), threading.Event()
    checks = []

    def opening(state, host, size, current):
        entered.set()
        assert release.wait(3)
        checks.append(current())

    viewer.open.side_effect = opening
    runtime.request_platform(MapPlatform.CESIUM)
    assert entered.wait(3)
    runtime.request_platform(MapPlatform.MAPLIBRE)
    release.set()
    flush(runtime)
    assert checks == [False]
    assert runtime.state.active is MapPlatform.MAPLIBRE


def test_hidden_screen_rejects_exploration_and_close_is_idempotent(mounted):
    """! @brief Verify that hidden screen rejects exploration and close is idempotent.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    runtime.stop()
    with pytest.raises(RuntimeError, match="Navigation"):
        runtime.request_explore(CesiumViewerState(GeoPoint(0.7, -1.4)))
    runtime.close()
    runtime.close()


def test_x11_resize_failure_returns_to_native_with_visible_error(mounted):
    """! @brief Verify that X11 resize failure returns to native with visible error.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    import subprocess

    runtime, native, viewer = mounted
    explore(runtime)
    viewer.tick.side_effect = subprocess.CalledProcessError(1, ["xdotool", "windowsize"])
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    assert runtime.state.active is MapPlatform.MAPLIBRE
    assert "xdotool" in runtime.state.status
    native.launch.assert_called_with(100)


def test_camera_requests_only_reach_current_exploration(mounted):
    """! @brief Verify that camera requests only reach current exploration.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    from ui.navigation.map_platform_if import ExplorationCameraAction

    runtime, native, viewer = mounted
    runtime.request_camera(ExplorationCameraAction.PAN_UP)
    flush(runtime)
    viewer.request_camera.assert_not_called()
    explore(runtime)
    runtime.request_camera(ExplorationCameraAction.ZOOM_IN)
    flush(runtime)
    viewer.request_camera.assert_called_once_with(ExplorationCameraAction.ZOOM_IN)
    old_generation = runtime._generation
    runtime.request_platform(MapPlatform.MAPLIBRE)
    flush(runtime)
    runtime._camera(ExplorationCameraAction.PAN_UP, old_generation)
    assert viewer.request_camera.call_count == 1


def test_vehicle_follow_preserves_zoom_and_pauses_for_manual_camera(mounted):
    """! @brief Verify that vehicle follow preserves zoom and pauses for manual camera.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    from ui.navigation.map_platform_if import ExplorationCameraAction

    runtime, native, viewer = mounted
    explore(runtime)
    point = GeoPoint(0.7, -1.4)
    runtime.update_position(point)
    runtime.request_follow(True)
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    viewer.update_position.assert_called_with(point, True)
    assert runtime.state.follow_enabled and runtime.state.position_available
    runtime.request_camera(ExplorationCameraAction.ZOOM_IN)
    flush(runtime)
    assert runtime.state.follow_enabled
    runtime.request_camera(ExplorationCameraAction.PAN_UP)
    flush(runtime)
    assert not runtime.state.follow_enabled
    runtime.request_camera(ExplorationCameraAction.RECENTER)
    flush(runtime)
    assert runtime.state.follow_enabled
    viewer.consume_manual_camera.return_value = True
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    viewer.update_position.assert_called_with(point, False)
    assert not runtime.state.follow_enabled


def test_stale_fix_hides_vehicle_and_waits_without_using_cached_origin(mounted, monkeypatch):
    """! @brief Verify that stale fix hides vehicle and waits without using cached origin.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    """
    from apps.orcUi import cesium_map_runtime as module

    runtime, native, viewer = mounted
    explore(runtime)
    point = GeoPoint(0.7, -1.4)
    now = [100.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])
    runtime.update_position(point)
    runtime.request_follow(True)
    runtime._send_position(runtime._generation)
    viewer.update_position.assert_called_with(point, True)
    now[0] = 111.0
    runtime._send_position(runtime._generation)
    viewer.update_position.assert_called_with(None, True)
    assert not runtime.state.position_available
    assert "Waiting" in runtime.state.status
    runtime.update_position(point)
    runtime._send_position(runtime._generation)
    viewer.update_position.assert_called_with(point, True)


def test_position_updates_are_coalesced_and_old_generation_cannot_follow(mounted):
    """! @brief Verify that position updates are coalesced and old generation cannot follow.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    explore(runtime)
    viewer.update_position.reset_mock()
    old_generation = runtime._generation
    for index in range(100):
        runtime.update_position(GeoPoint(0.7, -1.4 + index / 10000))
    viewer.update_position.assert_not_called()
    runtime._send_position(old_generation)
    assert viewer.update_position.call_count == 1
    runtime.request_platform(MapPlatform.MAPLIBRE)
    flush(runtime)
    runtime._send_position(old_generation)
    assert viewer.update_position.call_count == 1


def test_poi_results_are_cached_and_sent_only_to_the_active_3d_view(mounted):
    """! @brief Verify that POI results are cached and sent only to the active 3d view.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    overlay = PoiOverlayState(
        (MapMarker("fuel", GeoPoint(0.7, -1.4), MapMarkerKind.SEARCH_RESULT, "Fuel"),), "fuel"
    )
    runtime.update_poi_overlay(overlay)
    flush(runtime)
    viewer.update_poi_overlay.assert_not_called()
    explore(runtime)
    viewer.update_poi_overlay.assert_called_once_with(overlay)
    replacement = PoiOverlayState((), "")
    runtime.update_poi_overlay(replacement)
    flush(runtime)
    viewer.update_poi_overlay.assert_called_with(replacement)


def test_route_is_cached_replaced_and_cleared_only_on_active_3d_view(mounted):
    """! @brief Verify that route is cached replaced and cleared only on active 3d view.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    route = RouteOverlayState()
    runtime.update_route_overlay(route)
    flush(runtime)
    viewer.update_route_overlay.assert_not_called()
    explore(runtime)
    viewer.update_route_overlay.assert_called_once_with(route)
    runtime.update_route_overlay(RouteOverlayState())
    flush(runtime)
    assert viewer.update_route_overlay.call_count == 1  # equal empty snapshot is coalesced


def test_cesium_marker_selection_is_exposed_once_to_places(mounted):
    """! @brief Verify that Cesium marker selection is exposed once to places.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    explore(runtime)
    viewer.consume_poi_selection.return_value = "fuel-1"
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    viewer.consume_poi_selection.return_value = None
    assert runtime.poll_selected_marker_id() == "fuel-1"
    assert runtime.poll_selected_marker_id() is None


def test_one_browser_poll_timeout_keeps_terrain_and_success_resets_budget(mounted):
    """! @brief Verify that one browser poll timeout keeps terrain and success resets budget.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    runtime._stop_tick.set()
    runtime._ticker.join(timeout=2)
    explore(runtime)
    viewer.close.reset_mock()
    viewer.tick.side_effect = [TimeoutError("timed out"), True, TimeoutError("timed out"), True]
    for _ in range(4):
        runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
        assert runtime.state.active is MapPlatform.CESIUM
    viewer.close.assert_not_called()
    assert runtime._poll_timeouts == 0


def test_repeated_browser_poll_timeouts_restore_map_with_reason(mounted, caplog):
    """! @brief Verify that repeated browser poll timeouts restore map with reason.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    @param caplog Pytest capture fixture used to inspect log records.
    """
    runtime, native, viewer = mounted
    runtime._stop_tick.set()
    runtime._ticker.join(timeout=2)
    explore(runtime)
    viewer.tick.side_effect = TimeoutError("browser timed out")
    for _ in range(3):
        runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    assert runtime.state.active is MapPlatform.MAPLIBRE
    assert "browser timed out" in runtime.state.status
    assert "3D map returned to Map" in caplog.text


def test_layer_state_and_requests_are_scoped_to_current_terrain_generation(mounted):
    """! @brief Verify that layer state and requests are scoped to current terrain generation.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    from ui.navigation.map_layer_controls import MapLayerAction, MapLayerControl, MapLayerControls

    runtime, native, viewer = mounted
    runtime._stop_tick.set()
    runtime._ticker.join(timeout=2)
    runtime.request_layer(MapLayerAction.BUILDINGS)
    flush(runtime)
    viewer.request_layer.assert_not_called()
    explore(runtime)
    viewer.layer_controls = MapLayerControls(
        (MapLayerControl(MapLayerAction.BUILDINGS, "Buildings", True, False),)
    )
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    assert runtime.state.layer_controls == viewer.layer_controls
    runtime.request_layer(MapLayerAction.BUILDINGS)
    flush(runtime)
    viewer.request_layer.assert_called_once_with(MapLayerAction.BUILDINGS)
    stale = runtime._generation
    runtime.request_platform(MapPlatform.MAPLIBRE)
    flush(runtime)
    assert not runtime.state.layer_controls.controls
    viewer.request_layer.reset_mock()
    runtime._layer(MapLayerAction.BUILDINGS, stale)
    viewer.request_layer.assert_not_called()


def test_road_terrain_round_trip_reuses_browser_and_replays_latest_overlays(mounted):
    """! @brief Verify that road terrain round trip reuses browser and replays latest overlays.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, native, viewer = mounted
    explore(runtime)
    viewer.close.reset_mock()
    viewer.resume.reset_mock()
    runtime.request_platform(MapPlatform.MAPLIBRE)
    flush(runtime)
    viewer.suspend.assert_called_once_with()
    viewer.close.assert_not_called()
    runtime.resize(560, 280, 999)
    runtime.request_platform(MapPlatform.CESIUM)
    flush(runtime)
    viewer.resume.assert_called_once_with((560, 280))
    assert viewer.open.call_count == 1
    assert runtime.state.active is MapPlatform.CESIUM
    assert viewer.update_poi_overlay.call_count == 2
    assert viewer.update_route_overlay.call_count == 2


def test_failed_retained_browser_restarts_once(mounted):
    """! @brief Verify that failed retained browser restarts once.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, _, viewer = mounted
    explore(runtime)
    runtime.request_platform(MapPlatform.MAPLIBRE)
    flush(runtime)
    viewer.resume.side_effect = [RuntimeError("Chromium exited"), None]
    runtime.request_platform(MapPlatform.CESIUM)
    flush(runtime)
    assert viewer.open.call_count == 2
    assert runtime.state.active is MapPlatform.CESIUM
    assert not runtime.state.error


def test_new_destination_does_not_resume_stale_exploration(mounted):
    """! @brief Verify that new destination does not resume stale exploration.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, _, viewer = mounted
    explore(runtime)
    runtime.request_platform(MapPlatform.MAPLIBRE)
    flush(runtime)
    runtime.request_explore(CesiumViewerState(GeoPoint(0.8, -1.3), label="Another place"))
    flush(runtime)
    assert viewer.resume.call_count == 2
    assert viewer.open.call_count == 2
    assert viewer.open.call_args.args[0].label == "Another place"


def test_leaving_navigation_closes_hidden_retained_browser(mounted):
    """! @brief Verify that leaving navigation closes hidden retained browser.
    @param mounted Fixture with the mounted map runtime and its fake renderers.
    """
    runtime, _, viewer = mounted
    explore(runtime)
    runtime.request_platform(MapPlatform.MAPLIBRE)
    flush(runtime)
    viewer.close.reset_mock()
    runtime.stop()
    viewer.close.assert_called_once_with()
    runtime.launch(200)
    runtime.request_platform(MapPlatform.CESIUM)
    flush(runtime)
    assert viewer.resume.call_count == 2
    assert viewer.open.call_count == 2


def test_virtual_flight_workflow_returns_to_retained_live_fix(mounted):
    runtime, _, viewer = mounted
    viewer.consume_flight_actions.return_value = ()
    explore(runtime)
    runtime.request_follow(True)
    live = GeoPoint(0.6, -1.0)
    runtime.update_position(live)
    runtime.request_flight(FlightAction.START)
    assert runtime.flight_frame.position.latitude_rad == live.latitude_rad

    def render():
        runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)

    runtime.request_flight(FlightAction.RIGHT)
    render()
    assert viewer.update_flight.call_args.args[0].turn_rad_s > 0
    runtime.request_flight(FlightAction.CAMERA)
    render()
    assert viewer.update_flight.call_args.args[0].view is FlightView.FREE_LOOK
    viewer.consume_flight_actions.return_value = (FlightAction.CAMERA, FlightAction.PAUSE)
    render()
    viewer.consume_flight_actions.return_value = ()
    frame = viewer.update_flight.call_args.args[0]
    assert frame.paused and frame.view is FlightView.COCKPIT
    render()
    assert runtime.flight_frame == frame
    runtime.request_flight(FlightAction.PAUSE)
    assert not runtime.flight_frame.paused
    runtime.request_flight(FlightAction.RESET)
    assert runtime.flight_frame.view is FlightView.CHASE
    assert runtime.flight_frame.course_rad == 0
    latest = GeoPoint(0.61, -1.01)
    runtime.update_position(latest)
    runtime.request_flight(FlightAction.STOP)
    render()
    viewer.update_flight.assert_called_with(None)
    viewer.update_position.assert_called_with(latest, True)


def test_flight_renderer_disconnect_clears_session(mounted):
    runtime, native, viewer = mounted
    explore(runtime)
    viewer.consume_flight_actions.return_value = ()
    runtime.request_flight(FlightAction.START)
    viewer.update_flight.side_effect = RuntimeError("renderer disconnected")
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    assert runtime.flight_frame is None
    assert runtime.state.active is MapPlatform.MAPLIBRE
    assert "renderer disconnected" in runtime.state.status
    native.launch.assert_called_with(100)


def test_tracked_cockpit_and_free_look_share_viewer_then_restore_native(mounted):
    from dataclasses import replace

    from ui.navigation.aircraft_camera_if import AircraftCameraFrame, AircraftCameraMode

    runtime, _, viewer = mounted
    camera = Mock()
    runtime._aircraft_camera = camera
    origin = AircraftCameraFrame(AircraftCameraMode.COCKPIT, GeoPoint(0.7, -1.4, 3000))
    runtime.begin_aircraft_camera(origin.mode)
    flush(runtime)
    assert runtime.state.active is MapPlatform.CESIUM
    assert runtime.update_aircraft_camera(origin) == ""
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    viewer.update_aircraft_camera.assert_called_with(origin)
    viewer.update_flight.assert_not_called()
    viewer.update_position.assert_not_called()
    free = replace(origin, mode=AircraftCameraMode.FREE_LOOK)
    runtime.begin_aircraft_camera(free.mode)
    assert runtime.update_aircraft_camera(free) == ""
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    viewer.update_aircraft_camera.assert_called_with(free)
    viewer.consume_aircraft_camera_cancel.return_value = True
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    flush(runtime)
    viewer.update_aircraft_camera.assert_called_with(None)
    assert runtime.state.active is MapPlatform.MAPLIBRE
    camera.restore_aircraft_camera.assert_called_once()


def test_cesium_failure_cancels_tracked_mode_and_preserves_native(mounted):
    from ui.navigation.aircraft_camera_if import AircraftCameraFrame, AircraftCameraMode

    runtime, _, viewer = mounted
    camera = Mock()
    runtime._aircraft_camera = camera
    viewer.open.side_effect = RuntimeError("browser offline")
    runtime.begin_aircraft_camera(AircraftCameraMode.COCKPIT)
    flush(runtime)
    frame = AircraftCameraFrame(AircraftCameraMode.COCKPIT, GeoPoint(0.7, -1.4, 3000))
    assert "browser offline" in runtime.update_aircraft_camera(frame)
    runtime.end_aircraft_camera()
    assert runtime.state.active is MapPlatform.MAPLIBRE
    camera.restore_aircraft_camera.assert_called_once()


def test_orbit_uses_cesium_when_native_altitude_is_unavailable(mounted):
    from ui.navigation.aircraft_camera_if import AircraftCameraFrame, AircraftCameraMode

    runtime, _, viewer = mounted
    camera = Mock()
    camera.supports_aircraft_altitude = False
    camera.previously_reported_aircraft_altitude = False
    runtime._aircraft_camera = camera
    orbit = AircraftCameraFrame(AircraftCameraMode.ORBIT, GeoPoint(0.7, -1.4, 3300))

    assert runtime.aircraft_camera_limit(orbit.mode) == ""
    runtime.begin_aircraft_camera(orbit.mode)
    flush(runtime)
    assert runtime.state.active is MapPlatform.CESIUM
    assert runtime.update_aircraft_camera(orbit) == ""
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    viewer.update_aircraft_camera.assert_called_with(orbit)
    camera.render_aircraft_camera.assert_not_called()

    runtime.end_aircraft_camera()
    flush(runtime)
    assert runtime.state.active is MapPlatform.MAPLIBRE


def test_switch_from_cockpit_to_native_orbit_requires_fresh_native_capability(mounted):
    from ui.navigation.aircraft_camera_if import AircraftCameraFrame, AircraftCameraMode

    runtime, _, viewer = mounted
    camera = Mock()
    camera.supports_aircraft_altitude = True
    camera.previously_reported_aircraft_altitude = True
    camera.render_aircraft_camera.return_value = ""
    runtime._aircraft_camera = camera
    cockpit = AircraftCameraFrame(AircraftCameraMode.COCKPIT, GeoPoint(0.7, -1.4, 3000))
    runtime.begin_aircraft_camera(cockpit.mode)
    flush(runtime)
    runtime.update_aircraft_camera(cockpit)
    runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
    camera.supports_aircraft_altitude = False
    assert runtime.aircraft_camera_limit(AircraftCameraMode.ORBIT) == ""
    orbit = AircraftCameraFrame(AircraftCameraMode.ORBIT, GeoPoint(0.7, -1.4, 3300))
    runtime.begin_aircraft_camera(orbit.mode)
    flush(runtime)
    camera.invalidate_aircraft_renderer.assert_called_once()
    viewer.update_aircraft_camera.assert_called_with(None)
    assert runtime.update_aircraft_camera(orbit) == ""
    camera.render_aircraft_camera.assert_not_called()
    camera.supports_aircraft_altitude = True
    assert runtime.update_aircraft_camera(orbit) == ""
    camera.render_aircraft_camera.assert_called_once_with(orbit)


def test_chase_reuses_prewarmed_cesium_without_native_altitude_capability(monkeypatch):
    from ui.navigation.aircraft_camera_if import AircraftCameraFrame, AircraftCameraMode

    monkeypatch.setenv("ORC_CESIUM_PREWARM", "1")
    native, viewer, camera = Mock(), Mock(), Mock()
    viewer.tick.return_value = True
    camera.supports_aircraft_altitude = False
    runtime = CesiumMapRuntime(native, viewer, aircraft_camera=camera)
    try:
        runtime.launch(100)
        flush(runtime)
        viewer.open.assert_not_called()
        position = GeoPoint(0.7, -1.4)
        runtime.update_position(position)
        flush(runtime)
        viewer.open.assert_called_once()
        assert viewer.open.call_args.args[0].destination == position
        viewer.suspend.assert_called_once()
        native.stop.assert_not_called()

        assert runtime.aircraft_camera_limit(AircraftCameraMode.CHASE) == ""
        runtime.begin_aircraft_camera(AircraftCameraMode.CHASE)
        flush(runtime)
        viewer.open.assert_called_once()
        viewer.resume.assert_called_once()
        assert runtime.state.active is MapPlatform.CESIUM
        frame = AircraftCameraFrame(AircraftCameraMode.CHASE, GeoPoint(0.71, -1.4, 3000))
        assert runtime.update_aircraft_camera(frame) == ""
        runtime._worker.submit(runtime._tick, runtime._generation).result(timeout=3)
        viewer.update_aircraft_camera.assert_called_with(frame)
        runtime.end_aircraft_camera()
        flush(runtime)
        viewer.update_aircraft_camera.assert_called_with(None)
        assert runtime.state.active is MapPlatform.MAPLIBRE
        camera.restore_aircraft_camera.assert_called_once()
    finally:
        runtime.close()


def test_native_stays_running_until_cesium_is_revealed(mounted):
    runtime, native, viewer = mounted

    def opening(*args):
        native.stop.assert_not_called()
        viewer.resume.assert_not_called()

    def reveal(*args):
        native.stop.assert_not_called()
        viewer.update_position.assert_called()

    viewer.open.side_effect = opening
    viewer.resume.side_effect = reveal
    explore(runtime)
    native.stop.assert_called_once_with()
    assert runtime.state.active is MapPlatform.CESIUM


def test_foreground_adopts_matching_in_progress_prewarm(mounted, monkeypatch):
    runtime, native, viewer = mounted
    monkeypatch.setenv("ORC_CESIUM_PREWARM", "1")
    entered, release = threading.Event(), threading.Event()

    def opening(state, host, size, current):
        entered.set()
        assert release.wait(3)
        assert current()

    viewer.open.side_effect = opening
    runtime.update_position(GeoPoint(0.7, -1.4))
    try:
        assert entered.wait(3)
        runtime.request_platform(MapPlatform.CESIUM)
        native.stop.assert_not_called()
    finally:
        release.set()
    flush(runtime)
    viewer.open.assert_called_once()
    viewer.resume.assert_called_once()
    assert runtime.state.active is MapPlatform.CESIUM


def test_prewarm_cancelled_during_suspend_releases_viewer(mounted, monkeypatch):
    runtime, native, viewer = mounted
    monkeypatch.setenv("ORC_CESIUM_PREWARM", "1")
    viewer.suspend.side_effect = lambda: runtime.request_platform(MapPlatform.MAPLIBRE)
    runtime.update_position(GeoPoint(0.7, -1.4))
    flush(runtime)
    flush(runtime)
    assert runtime._retained_view is None
    viewer.close.assert_called()
    viewer.resume.assert_not_called()
    native.stop.assert_not_called()
