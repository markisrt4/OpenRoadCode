# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Forecast results must follow the active route and selected layers."""

from datetime import datetime, timezone
from unittest.mock import Mock, patch

from navigationforge.route_planning import GeoPoint, RouteResult

from common.units.unit_system import UnitSystem
from controllers.weather.route_weather import RouteCheckpoint, RouteWeather
from controllers.weather.route_weather_overlay_controller import RouteWeatherOverlayController
from frontends.common.map_weather_overlay_ui import MapWeatherOverlayUi
from frontends.common.weather_overlay_ui_group import WeatherOverlayUiGroup
from ui.weather.weather_overlay_ui_stub import WeatherOverlayUiStub


def component() -> tuple[RouteWeatherOverlayController, Mock, WeatherOverlayUiStub, Mock]:
    handler = Mock(active_route=None)
    provider = Mock()
    native, sink = Mock(), WeatherOverlayUiStub()
    group = WeatherOverlayUiGroup(MapWeatherOverlayUi(native, lambda: UnitSystem.IMPERIAL), sink)
    ui = RouteWeatherOverlayController(Mock(), handler, Mock(), provider, group)
    return ui, native, sink, provider


def forecasts() -> tuple[RouteWeather, ...]:
    checkpoint = RouteCheckpoint(GeoPoint.from_degrees(42, -83), datetime.now(timezone.utc), 0)
    return (RouteWeather(checkpoint, 0, 75, 16.09344, "snow"),)


def test_markers_include_selected_layers_and_correct_imperial_units() -> None:
    ui, native, _, _ = component()
    ui._enabled = True
    ui._forecasts = forecasts()
    ui.publish()
    feature = native.set_route_weather.call_args.args[0]["features"][0]
    assert feature["geometry"]["coordinates"] == [-83, 42]
    assert "32°F" in feature["properties"]["label"]
    assert "Precip 75%" in feature["properties"]["label"]
    assert "10 mph" in feature["properties"]["label"]
    ui._layers = frozenset({"rain"})
    ui.publish()
    label = native.set_route_weather.call_args.args[0]["features"][0]["properties"]["label"]
    assert "°F" not in label and "mph" not in label


def test_canceled_route_clears_markers_and_rejects_late_results() -> None:
    ui, native, _, _ = component()
    ui._enabled = True
    ui._forecasts = forecasts()
    ui._route_changed(None)
    assert native.set_route_weather.call_args.args[0]["features"] == []
    ui._complete(0, forecasts(), None)
    assert ui._forecasts == ()


def test_changed_route_retries_instead_of_accepting_previous_route_weather() -> None:
    ui, _, _, _ = component()
    ui._enabled = True
    ui._route = RouteResult(1, 300, (GeoPoint.from_degrees(42, -83),), ())
    ui._generation = 2
    with patch.object(ui, "refresh") as refresh:
        ui._complete(1, forecasts(), None)
        assert ui._forecasts == ()
    refresh.assert_called_once()


def test_failed_refresh_clears_old_weather_and_reports_unavailable() -> None:
    ui, native, _, _ = component()
    ui._enabled = True
    ui._forecasts = forecasts()
    ui._complete(0, (), "offline")
    assert ui._forecasts == ()
    assert "unavailable: offline" in ui._status
    assert native.set_route_weather.call_args.args[0]["features"] == []


def test_guidance_progress_updates_remaining_route_and_completion_clears_it() -> None:
    ui, _, _, _ = component()
    message = Mock()
    message.data.route_complete = False
    message.data.distance_along_route_m = 100
    message.data.distance_remaining_m = 300
    ui._guidance_changed(message)
    assert ui._progress == 0.25
    ui._forecasts = forecasts()
    message.data.route_complete = True
    ui._guidance_changed(message)
    assert ui._route is None and ui._forecasts == ()


def test_closed_component_ignores_late_completions_and_closes_provider() -> None:
    ui, _, _, provider = component()
    ui._enabled = True
    ui.close()
    ui._complete(ui._generation, forecasts(), None)
    assert ui._forecasts == ()
    provider.close.assert_called_once()


def test_route_contract_normalizes_temperature_wind_and_probability() -> None:
    ui, _, sink, _ = component()
    ui._enabled = True
    ui._forecasts = forecasts()
    ui.publish()
    point = sink.route_state.points[0]
    assert point.temperature_k == 273.15
    assert point.wind_speed_m_s == 16.09344 / 3.6
    assert point.rain_probability == 0.75
