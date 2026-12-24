"""Attach a blank browser before WebGL navigation and own cleanup on every path."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from apps.launchers import cesium_embedded_viewer as module
from ui.navigation import GeoPoint
from ui.navigation.cesium_viewer_state import CesiumViewerState


@pytest.fixture
def native(tmp_path, monkeypatch):
    events = []
    absent = tmp_path / "absent"
    for name in (
        "preferred_imagery_directory",
        "detroit_building_directory",
        "preferred_tiles_directory",
    ):
        monkeypatch.setattr(module, name, lambda *args: absent)
    monkeypatch.setattr(module, "load_installed_terrain_catalog", lambda *args: None)
    monkeypatch.setattr(module, "installed_imagery_pyramids", lambda: ())
    monkeypatch.setattr(module, "load_imagery_stack", lambda: ())
    monkeypatch.setattr(module, "openroadcode_data_dir", lambda *args: tmp_path / "packs")
    roads = Mock(name="roads")
    monkeypatch.setattr(module.LocalRoadOverlay, "installed", lambda: roads)
    monkeypatch.setattr(module, "sdk_directory", lambda: tmp_path / "sdk")
    monkeypatch.setattr(module, "logging_file_path", lambda app, name: tmp_path / name)
    browser = Mock()
    browser.is_running.return_value = True
    server = Mock(url="http://127.0.0.1:12345/")
    server.close_requested.is_set.return_value = False
    server.close.side_effect = lambda: events.append("server.close")
    browser.stop.side_effect = lambda *args, **kwargs: events.append("browser.stop")
    servers = Mock(return_value=server)
    monkeypatch.setattr(module, "CesiumViewerServer", servers)

    def make_browser(**kwargs):
        assert kwargs["url"] == "about:blank"
        assert "--no-first-run" in kwargs["extra_arguments"]
        assert "--no-default-browser-check" in kwargs["extra_arguments"]
        (Path(kwargs["profile_path"]) / "DevToolsActivePort").write_text("54321\n/path\n")
        events.append("browser.blank")
        return browser

    browsers = Mock(side_effect=make_browser)
    monkeypatch.setattr(module, "BrowserKioskLauncher", browsers)
    devtools = Mock()
    devtools.system_info.return_value = {
        "gpu": {"auxAttributes": {"glRenderer": "ANGLE SwiftShader fixture"}}
    }
    devtools.targets.return_value = [
        SimpleNamespace(url="about:blank", web_socket_debugger_url="ws://fixture")
    ]

    def command(*args):
        if args[1] == "Page.navigate":
            events.append("page.navigate")
            return {}
        return {"result": {"value": {"ready": True}}}

    devtools.command.side_effect = command
    monkeypatch.setattr(module, "ChromiumDevToolsClient", Mock(return_value=devtools))
    embedder = Mock()
    embedder.supported.return_value = True
    embedder.embed.side_effect = lambda *args, **kwargs: events.append("window.embed")
    viewer = module.CesiumEmbeddedViewer(embedder=embedder)
    yield SimpleNamespace(
        viewer=viewer,
        browser=browser,
        server=server,
        servers=servers,
        roads=roads,
        browsers=browsers,
        embedder=embedder,
        devtools=devtools,
        events=events,
    )
    viewer.close()


def test_installed_roads_are_passed_to_local_viewer(native):
    native.viewer.open(CesiumViewerState(GeoPoint(0.7, -1.4)), 42, (800, 600))
    assert native.servers.call_args.kwargs["roads"] is native.roads


def state():
    return CesiumViewerState(GeoPoint(0.7, -1.4), label="Place")


def test_blank_window_is_attached_before_webgl_load_and_closed_before_http_origin(native):
    native.viewer.open(state(), 100, (640, 320))
    assert native.servers.call_args.args[1].embedded is True
    assert native.events.index("window.embed") < native.events.index("page.navigate")
    native.devtools.command.assert_any_call(
        native.devtools.targets.return_value[0], "Page.navigate", {"url": native.server.url}
    )
    profile = Path(native.browsers.call_args.kwargs["profile_path"])
    assert profile.exists()
    assert native.viewer.tick((500, 300))
    native.embedder.resize.assert_called_once_with(500, 300)
    native.server.close_requested.is_set.return_value = True
    assert not native.viewer.tick((500, 300))
    native.viewer.close()
    assert not profile.exists()
    assert native.events.index("browser.stop") < native.events.index("server.close")
    native.viewer.close()
    native.browser.stop.assert_called_once()


def test_cancel_after_attachment_does_not_navigate_and_releases_owned_resources(native):
    cancelled = False

    def attach(*args, **kwargs):
        nonlocal cancelled
        cancelled = True

    native.embedder.embed.side_effect = attach
    native.viewer.open(state(), 100, (640, 320), lambda: not cancelled)
    native.devtools.command.assert_not_called()
    native.browser.stop.assert_called_once()
    native.server.close.assert_called_once()
    assert not Path(native.browsers.call_args.kwargs["profile_path"]).exists()


def test_navigation_failure_cleans_up_browser_profile_and_server(native):
    native.devtools.command.side_effect = RuntimeError("CDP failed")
    with pytest.raises(RuntimeError, match="CDP failed"):
        native.viewer.open(state(), 100, (640, 320))
    native.browser.stop.assert_called_once()
    native.server.close.assert_called_once()
    assert not Path(native.browsers.call_args.kwargs["profile_path"]).exists()


def test_missing_embedding_tool_fails_before_browser_launch(native):
    native.embedder.supported.return_value = False
    with pytest.raises(RuntimeError, match="xdotool"):
        native.viewer.open(state(), 100, (640, 320))
    native.browsers.assert_not_called()


def test_loading_has_its_own_deadline_after_slow_x11_attachment(native, monkeypatch):
    # Window attachment consumes the original startup budget. Navigation must
    # still get its own budget rather than timing out before consulting DevTools.
    monkeypatch.setattr(module.time, "monotonic", Mock(side_effect=[0, 0, 20, 20, 21, 21]))
    native.viewer.open(state(), 100, (640, 320))
    assert native.devtools.command.call_count == 2


def test_render_error_releases_owned_surface(native):
    native.devtools.command.side_effect = lambda target, method, params: (
        {}
        if method == "Page.navigate"
        else {"result": {"value": {"ready": False, "error": "WebGL unavailable"}}}
    )
    with pytest.raises(RuntimeError, match="WebGL unavailable"):
        native.viewer.open(state(), 100, (640, 320))
    native.browser.stop.assert_called_once()
    native.server.close.assert_called_once()


def test_camera_requests_validate_actions_before_browser_commands(native):
    from ui.navigation.map_platform_if import ExplorationCameraAction

    native.viewer.open(state(), 100, (640, 320))
    native.devtools.command.return_value = {"result": {"value": True}}
    native.devtools.command.side_effect = None
    native.viewer.request_camera(ExplorationCameraAction.PAN_UP)
    assert '"pan-up"' in native.devtools.command.call_args.args[2]["expression"]
    with pytest.raises(ValueError):
        native.viewer.request_camera("arbitrary JS")


def test_startup_waits_for_rendered_frame_before_exposing_session(native, monkeypatch):
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    polls = []

    def command(target, method, parameters):
        if method == "Page.navigate":
            return {}
        assert native.viewer._server is None
        polls.append(True)
        return {"result": {"value": {"ready": len(polls) > 1}}}

    native.devtools.command.side_effect = command
    native.viewer.open(state(), 100, (640, 320))
    assert len(polls) == 2
    assert native.viewer._server is native.server


def test_cancellation_while_waiting_for_frame_closes_surface(native, monkeypatch):
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    cancelled = False

    def command(target, method, parameters):
        nonlocal cancelled
        if method == "Runtime.evaluate":
            cancelled = True
        return {"result": {"value": {"ready": False}}}

    native.devtools.command.side_effect = command
    native.viewer.open(state(), 100, (640, 320), lambda: not cancelled)
    native.browser.stop.assert_called_once()
    assert native.viewer._server is None


def test_vehicle_fix_and_manual_camera_observation_use_owned_browser(native):
    native.viewer.open(state(), 100, (640, 320))
    native.devtools.command.side_effect = None
    native.devtools.command.return_value = {"result": {"value": True}}
    native.viewer.update_position(GeoPoint(0.7, -1.4), True)
    expression = native.devtools.command.call_args.args[2]["expression"]
    assert "latitude_rad" in expression and ", true)" in expression
    native.devtools.command.return_value = {"result": {"value": {"revision": 2, "poi": None}}}
    native.viewer.tick((640, 320))
    assert native.viewer.consume_manual_camera()
    assert not native.viewer.consume_manual_camera()
    native.viewer.tick((640, 320))
    assert not native.viewer.consume_manual_camera()
    native.viewer.close()
    with pytest.raises(RuntimeError, match="not ready"):
        native.viewer.update_position(None, True)


def test_poi_overlay_is_sent_as_semantic_marker_document(native):
    from ui.navigation import MapMarker, MapMarkerKind
    from ui.navigation.poi_overlay_state import PoiOverlayState

    native.viewer.open(state(), 100, (640, 320))
    native.devtools.command.side_effect = None
    native.devtools.command.return_value = {"result": {"value": True}}
    overlay = PoiOverlayState(
        (MapMarker("cafe", GeoPoint(0.7, -1.4), MapMarkerKind.SEARCH_RESULT, "Cafe"),), "food"
    )
    native.viewer.update_poi_overlay(overlay)
    expression = native.devtools.command.call_args.args[2]["expression"]
    assert "ORCUpdatePois" in expression and "Cafe" in expression and "search_result" in expression


def test_tick_consumes_semantic_poi_selection(native):
    native.viewer.open(state(), 100, (640, 320))
    native.devtools.command.side_effect = None
    native.devtools.command.return_value = {"result": {"value": {"revision": 0, "poi": "cafe"}}}
    native.viewer.tick((640, 320))
    assert native.viewer.consume_poi_selection() == "cafe"
    assert native.viewer.consume_poi_selection() is None


def test_route_overlay_is_sent_as_semantic_route_document(native):
    from ui.navigation import RouteGeometry, RouteOverlayState

    native.viewer.open(state(), 100, (640, 320))
    native.devtools.command.side_effect = None
    native.devtools.command.return_value = {"result": {"value": True}}
    overlay = RouteOverlayState(
        RouteGeometry((GeoPoint(0.7, -1.4), GeoPoint(0.71, -1.39))),
        destination=GeoPoint(0.71, -1.39),
    )
    native.viewer.update_route_overlay(overlay)
    expression = native.devtools.command.call_args.args[2]["expression"]
    assert "ORCUpdateRoute" in expression and "latitude_rad" in expression


def test_renderer_overrides_are_explicit_and_preserve_default(monkeypatch):
    monkeypatch.delenv("OPENROAD_CESIUM_RENDERER", raising=False)
    assert module._rendering_arguments() == ()
    monkeypatch.setenv("OPENROAD_CESIUM_RENDERER", "hardware-override")
    assert module._rendering_arguments() == ("--ignore-gpu-blocklist",)
    monkeypatch.setenv("OPENROAD_CESIUM_RENDERER", "software")
    flags = module._rendering_arguments()
    assert "--use-angle=swiftshader" in flags
    assert "--disable-gpu-compositing" in flags
    assert "--disable-features=Vulkan" in flags
    monkeypatch.setenv("OPENROAD_CESIUM_RENDERER", "unknown")
    with pytest.raises(ValueError, match="OPENROAD_CESIUM_RENDERER"):
        module._rendering_arguments()


def test_renderer_and_stages_are_logged_before_terrain_navigation(native):
    import json

    native.viewer.open(state(), 100, (640, 320))
    log = native.browsers.call_args.kwargs["log_file"].parent / "cesium-stages.log"
    records = [json.loads(line) for line in log.read_text().splitlines()]
    stages = [record["stage"] for record in records]
    assert stages.index("graphics-info") < stages.index("terrain-navigation")
    assert stages.index("window-attached") < stages.index("graphics-info")
    gpu = next(record["gpu"] for record in records if record["stage"] == "graphics-info")
    assert gpu["auxAttributes"]["glRenderer"] == "ANGLE SwiftShader fixture"
    assert "first-frame-ready" in stages


def test_unavailable_graphics_diagnostics_do_not_block_viewer(native):
    native.devtools.system_info.side_effect = TimeoutError("diagnostic timeout")
    native.viewer.open(state(), 100, (640, 320))
    assert native.viewer.tick((640, 320))


def test_system_info_uses_browser_target_not_page_target():
    from protocols.chromium.chromium_devtools_client import ChromiumDevToolsClient

    client = ChromiumDevToolsClient()
    client.version = Mock(return_value={"webSocketDebuggerUrl": "ws://127.0.0.1:9223/browser/id"})
    client._command = Mock(return_value={"gpu": {}})
    assert client.system_info() == {"gpu": {}}
    client._command.assert_called_once_with(
        "ws://127.0.0.1:9223/browser/id", "SystemInfo.getInfo", {}
    )


def test_layer_snapshot_and_semantic_requests_use_owned_browser(native):
    from ui.navigation.map_layer_controls import MapLayerAction

    native.viewer.open(state(), 100, (640, 320))
    native.devtools.command.side_effect = None
    native.devtools.command.return_value = {
        "result": {
            "value": {
                "revision": 0,
                "poi": None,
                "controls": [
                    {
                        "action": "buildings",
                        "label": "Buildings",
                        "available": True,
                        "enabled": False,
                    }
                ],
            }
        }
    }
    native.viewer.tick((640, 320))
    control = native.viewer.layer_controls.controls[0]
    assert control.action is MapLayerAction.BUILDINGS
    assert control.available and not control.enabled
    native.devtools.command.return_value = {"result": {"value": True}}
    native.viewer.request_layer(MapLayerAction.BUILDINGS)
    assert (
        native.devtools.command.call_args.args[2]["expression"]
        == 'window.ORCMapLayerAction("buildings")'
    )
    native.viewer.close()
    assert not native.viewer.layer_controls.controls
    with pytest.raises(RuntimeError, match="not ready"):
        native.viewer.request_layer(MapLayerAction.BUILDINGS)


def test_suspend_and_resume_only_unmap_and_map_owned_window(native, monkeypatch):
    run = Mock()
    monkeypatch.setattr(module.subprocess, "run", run)
    native.viewer.open(state(), 100, (640, 320))
    native.embedder.window_id = 1234
    native.embedder.embed.reset_mock()
    native.viewer.suspend()
    native.viewer.resume((800, 400))
    assert [call.args[0] for call in run.call_args_list] == [
        ["xdotool", "windowunmap", "1234"],
        ["xdotool", "windowmap", "1234"],
    ]
    native.embedder.reveal.assert_called_once_with(800, 400)
    native.embedder.embed.assert_not_called()
    assert native.browsers.call_count == 1
    native.browser.stop.assert_not_called()


def test_resume_rejects_dead_browser_before_mapping(native):
    native.viewer.open(state(), 100, (640, 320))
    native.browser.is_running.return_value = False
    with pytest.raises(RuntimeError, match="Retained Chromium exited"):
        native.viewer.resume((640, 320))


def test_browser_launch_precedes_catalog_discovery(native, monkeypatch):
    native.browser.launch.side_effect = lambda *args: native.events.append("browser.launch")

    def imagery():
        native.events.append("catalog.load")
        return ()

    monkeypatch.setattr(module, "load_imagery_stack", imagery)
    native.viewer.open(state(), 100, (640, 320))
    assert native.events.index("browser.launch") < native.events.index("catalog.load")
    assert native.embedder.embed.call_args.kwargs["concealed"] is True


def test_catalog_cache_invalidates_on_pack_install_and_removal(native, monkeypatch, tmp_path):
    loader = Mock(return_value=())
    monkeypatch.setattr(module, "load_imagery_stack", loader)
    native.viewer.open(state(), 100, (640, 320))
    native.viewer.open(state(), 100, (640, 320))
    loader.assert_called_once_with()
    manifest = tmp_path / "packs" / "test-imagery-active" / "manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}")
    native.viewer.open(state(), 100, (640, 320))
    assert loader.call_count == 2
    manifest.unlink()
    native.viewer.open(state(), 100, (640, 320))
    assert loader.call_count == 3


def test_catalog_failure_stops_early_browser(native, monkeypatch):
    monkeypatch.setattr(
        module, "load_imagery_stack", Mock(side_effect=ValueError("invalid catalog"))
    )
    with pytest.raises(ValueError, match="invalid catalog"):
        native.viewer.open(state(), 100, (640, 320))
    native.browser.stop.assert_called_once()
    native.servers.assert_not_called()


@pytest.mark.parametrize("url", ["", "chrome://newtab/", "about:blank"])
def test_alternative_startup_page_navigates(native, url):
    target = SimpleNamespace(url=url, web_socket_debugger_url="ws://fixture")
    native.devtools.targets.return_value = (target,)
    native.viewer.open(state(), 100, (640, 320))
    native.devtools.command.assert_any_call(target, "Page.navigate", {"url": native.server.url})


def test_startup_target_rejects_ambiguity_and_missing_socket():
    from protocols.chromium.chromium_devtools_client import DevToolsTarget

    first = DevToolsTarget("1", "", "chrome://newtab/", "ws://first")
    second = DevToolsTarget("2", "", "chrome://welcome/", "ws://second")
    exact = DevToolsTarget("3", "", "about:blank", "ws://exact")
    missing = DevToolsTarget("4", "", "about:blank", "")
    assert module._startup_target((), "about:blank") is None
    assert module._startup_target((first, second), "about:blank") is None
    assert module._startup_target((missing,), "about:blank") is None
    assert module._startup_target((first, exact), "about:blank") == exact


def test_traffic_rejection_retries_without_closing_viewer(native):
    from ui.adsb.aircraft_overlay_state import AircraftOverlayState, AircraftPoint

    native.viewer.open(state(), 100, (640, 320))
    native.viewer._aircraft_state = lambda: AircraftOverlayState(
        enabled=True, aircraft=(AircraftPoint("ABC123", GeoPoint(0.7, -1.4)),)
    )
    traffic = []

    def command(target, method, params):
        if "ORCUpdateTraffic" in params["expression"]:
            traffic.append(params["expression"])
            return {"result": {"value": len(traffic) > 1}}
        return {"result": {"value": {}}}

    native.devtools.command.side_effect = command
    assert native.viewer.tick((640, 320))
    assert native.viewer.tick((640, 320))
    assert native.viewer.tick((640, 320))
    assert len(traffic) == 2
    native.browser.stop.assert_not_called()


def test_traffic_filters_invalid_reports_and_deduplicates_metadata(native):
    from ui.adsb.aircraft_overlay_state import AircraftOverlayState, AircraftPoint

    native.viewer.open(state(), 100, (640, 320))
    valid = AircraftPoint("ABC123", GeoPoint(0.7, -1.4))
    invalid = AircraftPoint("DEF456", GeoPoint(0.7, -1.4), gnss_altitude_m=float("nan"))
    source = Mock(
        side_effect=[
            AircraftOverlayState(True, (valid, invalid), status="first"),
            AircraftOverlayState(True, (valid, invalid), status="second"),
        ]
    )
    native.viewer._aircraft_state = source
    native.devtools.command.side_effect = None
    native.devtools.command.return_value = {"result": {"value": True}}
    native.viewer._update_aircraft()
    expression = native.devtools.command.call_args.args[2]["expression"]
    assert "ABC123" in expression
    assert "DEF456" not in expression
    native.devtools.command.reset_mock()
    native.viewer._update_aircraft()
    native.devtools.command.assert_not_called()
