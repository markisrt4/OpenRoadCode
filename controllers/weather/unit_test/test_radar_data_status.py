# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Data health must distinguish empty images from unavailable and stale imagery."""

from unittest.mock import Mock, patch

from controllers.weather.radar_replay_controller import RadarReplayController
from controllers.weather.radar_tile_status import RadarTileStatus
from ui.weather.radar_ui_if import RadarPalette
from ui.weather.radar_ui_stub import RadarUiStub


def replay(
    tiles: RadarTileStatus | None = None, *, forecast: bool = False
) -> tuple[RadarReplayController, Mock, RadarUiStub, Mock]:
    if tiles is None:
        tiles = RadarTileStatus()
    backend = Mock(
        enabled=True,
        frame_time=1000,
        frame_times=(900, 1000),
        frame_index=1,
        palette=RadarPalette.UNIVERSAL,
        is_forecast=forecast,
        frame_tile_status=tiles,
    )
    host, ui = Mock(), RadarUiStub()
    controller = RadarReplayController(host, ui, backend)
    controller._clock = lambda: 1100
    return controller, host, ui, backend


def test_empty_tiles_are_not_reported_as_missing_or_dry_weather() -> None:
    controller, _, ui, backend = replay(RadarTileStatus(loaded=2, has_echoes=False))
    controller._emit()
    assert ui.state.data_status == "Loaded tiles have no visible echoes"
    assert "dry" not in ui.state.data_status.lower()
    backend.frame_tile_status = RadarTileStatus()
    controller._emit()
    assert ui.state.data_status == "Waiting for map imagery…"


def test_partial_failure_is_not_masked_by_successful_tiles() -> None:
    controller, _, ui, backend = replay(RadarTileStatus(loaded=2, failed=1, has_echoes=True))
    controller._emit()
    assert ui.state.data_status == "Some map imagery unavailable"
    backend.frame_tile_status = RadarTileStatus(failed=1)
    controller._emit()
    assert ui.state.data_status == "Map imagery unavailable"


def test_old_history_selection_does_not_make_fresh_source_stale() -> None:
    controller, _, ui, backend = replay(RadarTileStatus(loaded=1, has_echoes=True))
    backend.frame_time = 1
    controller._emit()
    assert ui.state.data_status == "Imagery loaded"
    controller._clock = lambda: 4000
    controller._emit()
    assert "over 30 minutes old" in ui.state.data_status


def test_expired_forecast_is_labelled_separately_from_observed_radar() -> None:
    controller, _, ui, _ = replay(RadarTileStatus(loaded=1, has_echoes=True), forecast=True)
    controller._emit()
    assert ui.state.data_status.startswith("Forecast period has ended")


def test_refresh_and_loading_states_are_distinct_and_failure_is_preserved() -> None:
    controller, _, ui, _ = replay(RadarTileStatus(pending=1))
    controller._emit()
    assert ui.state.data_status == "Loading map imagery…"
    controller._refreshing = True
    controller._emit()
    assert ui.state.data_status == "Refreshing radar data…"
    controller._refreshing = False
    controller._radar_load_failed("offline")
    assert ui.state.data_status == "Radar unavailable"
    assert ui.state.status == "Radar unavailable: offline"


def test_hidden_and_closed_health_callbacks_cannot_update_or_reschedule() -> None:
    controller, host, ui, _ = replay()
    controller.request_navigation_visible(True)
    old = host.schedule_ui_callback.call_args.args[1]
    controller.request_navigation_visible(False)
    with patch.object(ui, "set_radar_state") as set_state:
        before = host.schedule_ui_callback.call_count
        old()
        set_state.assert_not_called()
        assert host.schedule_ui_callback.call_count == before
        controller.close()
        old()
        set_state.assert_not_called()
