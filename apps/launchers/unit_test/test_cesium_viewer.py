"""Standalone viewer state, transport isolation, and resource ownership."""

import json
import math
import re
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from apps.launchers.cesium_embedded_viewer import CesiumEmbeddedViewer
from apps.launchers.component_test.cesium_viewer_cli import run
from ui.adsb.aircraft_overlay_state import AircraftOverlayState, AircraftPoint
from ui.navigation import GeoPoint
from ui.navigation.cesium_viewer_state import CesiumViewerState
from ui.navigation.virtual_flight_if import VirtualFlightFrame


@pytest.mark.parametrize("latitude,longitude", [(math.nan, 0), (2, 0), (0, 4)])
def test_invalid_destination_cannot_reach_browser(latitude, longitude):
    with pytest.raises(ValueError):
        CesiumViewerState(GeoPoint(latitude, longitude))


def test_local_state_and_sdk_are_served_without_dataset_credentials(server, state):
    with urllib.request.urlopen(server.url + "config.json") as response:
        document = json.load(response)
    assert document["latitude_rad"] == state.destination.latitude_rad
    assert document["tilt_rad"] == math.pi / 4
    assert "close_token" in document
    with urllib.request.urlopen(server.url + "sdk/Cesium.js") as response:
        assert response.read() == b"sdk"


def test_server_does_not_expose_files_outside_asset_mount(server):
    with pytest.raises(urllib.error.HTTPError) as failure:
        urllib.request.urlopen(server.url + "sdk/%2e%2e/secret.txt")
    assert failure.value.code == 404


def test_foreign_host_cannot_read_close_token(server):
    request = urllib.request.Request(
        server.url + "config.json", headers={"Host": "foreign.example"}
    )
    with pytest.raises(urllib.error.HTTPError) as failure:
        urllib.request.urlopen(request)
    assert failure.value.code == 403


def test_only_authorized_close_requests_stop_this_viewer(server):
    request = urllib.request.Request(server.url + "close", method="POST")
    with pytest.raises(urllib.error.HTTPError) as failure:
        urllib.request.urlopen(request)
    assert failure.value.code == 403
    assert not server.close_requested.is_set()
    with urllib.request.urlopen(server.url + "config.json") as response:
        token = json.load(response)["close_token"]
    request = urllib.request.Request(
        server.url + "close", method="POST", headers={"X-ORC-Token": token}
    )
    with urllib.request.urlopen(request) as response:
        assert response.status == 200
    assert server.close_requested.wait(1)


@pytest.mark.parametrize("fails", [False, True])
def test_launcher_owns_only_isolated_browser_and_cleans_up_on_start_failure(state, fails):
    server, browser = Mock(), Mock()
    server.close_requested.wait.return_value = True
    if fails:
        browser.launch.side_effect = RuntimeError("browser failed")
    calls = Mock()
    calls.attach_mock(browser.stop, "browser_stop")
    calls.attach_mock(server.close, "server_close")
    with (
        patch(
            "apps.launchers.component_test.cesium_viewer_cli.CesiumViewerServer",
            return_value=server,
        ),
        patch(
            "apps.launchers.component_test.cesium_viewer_cli.BrowserKioskLauncher",
            return_value=browser,
        ) as create,
        patch(
            "apps.launchers.component_test.cesium_viewer_cli.logging_file_path",
            return_value=Path("unused.log"),
        ),
    ):
        if fails:
            with pytest.raises(RuntimeError, match="browser failed"):
                run(state, Path("sdk"), ":1")
        else:
            assert run(state, Path("sdk"), ":1") == 0
    arguments = create.call_args.kwargs
    assert re.fullmatch(arguments["process_pattern"], arguments["profile_path"])
    assert not arguments["kiosk"]
    assert not Path(arguments["profile_path"]).exists()
    assert [call[0] for call in calls.mock_calls] == ["browser_stop", "server_close"]


def test_layer_defaults_and_visibility_contract(state):
    from dataclasses import replace

    assert state.document()["buildings_visible"] is True
    assert state.distance_m == 1500
    changed = replace(state, buildings_visible=False)
    assert changed.document()["buildings_visible"] is False


def test_terrain_visibility_is_explicit_boolean_snapshot_state(state):
    from dataclasses import replace

    assert state.document()["terrain_visible"] is True
    assert replace(state, terrain_visible=False).document()["terrain_visible"] is False
    with pytest.raises(ValueError, match="visibility"):
        replace(state, terrain_visible="false")


def test_terrain_cues_are_optional_boolean_snapshot_state(state):
    from dataclasses import replace

    assert state.document()["terrain_shading_visible"] is False
    assert (
        replace(state, terrain_shading_visible=True).document()["terrain_shading_visible"] is True
    )
    with pytest.raises(ValueError, match="visibility"):
        replace(state, terrain_shading_visible="true")


def test_pitch_control_contract_uses_finite_si_angles(state):
    import math
    from dataclasses import replace

    assert state.document()["pitch_step_rad"] == math.pi / 18
    assert 0 < state.document()["maximum_tilt_rad"] < math.pi / 2
    for step, limit in ((0, 1), (1, math.pi / 2), (float("nan"), 1)):
        with pytest.raises(ValueError, match="pitch"):
            replace(state, pitch_step_rad=step, maximum_tilt_rad=limit)


def test_relief_and_pan_contracts_have_safe_defaults(state):
    from dataclasses import replace

    assert state.document()["terrain_scale"] == 1
    assert state.document()["pan_step_fraction"] == 0.15
    assert replace(state, terrain_scale=4).document()["terrain_scale"] == 4
    for value in (0, 5, True, 2.5):
        with pytest.raises(ValueError, match="Terrain scale"):
            replace(state, terrain_scale=value)
    for value in (0, 2, float("nan")):
        with pytest.raises(ValueError, match="Pan step"):
            replace(state, pan_step_fraction=value)


def test_embedded_presentation_flag_is_boolean_and_optional(state):
    from dataclasses import replace

    assert state.document()["embedded"] is False
    assert replace(state, embedded=True).document()["embedded"] is True
    with pytest.raises(ValueError, match="visibility"):
        replace(state, embedded="true")


def test_embedded_start_page_is_local_and_does_not_create_a_gpu_canvas(server):
    with urllib.request.urlopen(server.url + "embedded-start.html") as response:
        page = response.read().decode()
    assert "Loading 3D map" in page
    assert "<script" not in page
    assert "<canvas" not in page
    assert "/sdk/" not in page


def test_browser_receives_independent_flight_and_adsb_snapshots():
    point = GeoPoint(0.6, -1.4, 1500)
    state = AircraftOverlayState(
        enabled=True, aircraft=(AircraftPoint("ABC123", point, gnss_altitude_m=1700),)
    )
    viewer = CesiumEmbeddedViewer(aircraft_state=lambda: state)
    viewer._devtools = Mock()
    command = viewer._devtools.command
    command.return_value = {"result": {"value": True}}
    viewer._update_aircraft()
    viewer.update_flight(VirtualFlightFrame(point))
    viewer.update_flight(None)
    viewer._update_aircraft()
    traffic, flight, cleared = [call.args[2]["expression"] for call in command.call_args_list]
    assert traffic.startswith("window.ORCUpdateTraffic(")
    assert json.loads(traffic.removeprefix("window.ORCUpdateTraffic(")[:-1])[0]["id"] == "ABC123"
    assert flight.startswith("window.ORCUpdateFlight(")
    assert cleared == "window.ORCUpdateFlight(null)"
