# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""City weather must stay separate from radar and reject obsolete viewport results."""

from unittest.mock import Mock, patch

from common.units.unit_system import UnitSystem
from controllers.weather.city_weather import CityWeatherHours, WeatherCity
from controllers.weather.city_weather_overlay_controller import CityWeatherOverlayController
from frontends.common.map_weather_overlay_ui import MapWeatherOverlayUi
from frontends.common.weather_overlay_format import city_time_label
from frontends.common.weather_overlay_ui_group import WeatherOverlayUiGroup
from protocols.map_renderer.map_weather_city_source import RawWeatherCity, decode_city_result
from ui.weather.weather_overlay_ui_stub import WeatherOverlayUiStub

ANCHOR = 1791028800
CITY = WeatherCity("Detroit", 42.33, -83.05)


def component() -> tuple[
    CityWeatherOverlayController, Mock, WeatherOverlayUiStub, Mock, Mock, Mock
]:
    host, provider, source = Mock(), Mock(), Mock()
    source.poll.return_value = None
    native, sink = Mock(), WeatherOverlayUiStub()
    group = WeatherOverlayUiGroup(MapWeatherOverlayUi(native, lambda: UnitSystem.IMPERIAL), sink)
    ui = CityWeatherOverlayController(
        host, provider, source, native.search_weather_cities, group, clock=lambda: ANCHOR
    )
    ui._visible = True
    return ui, native, sink, host, provider, source


def weather() -> tuple[CityWeatherHours, ...]:
    return (
        CityWeatherHours(
            CITY,
            tuple(ANCHOR + h * 3600 for h in range(-24, 25)),
            (0,) * 49,
            (16.09344,) * 49,
            (25.4,) * 49,
        ),
    )


def test_city_query_timeout_reports_transport_failure_and_retries() -> None:
    ui, native, _, host, _, _ = component()
    ui.enabled = True
    ui._pending_id = 1
    ui._last_query = 0
    with patch("controllers.weather.city_weather_overlay_controller.monotonic", return_value=11):
        ui._poll(ui._poll_generation)
    assert "check the map renderer and message bus" in ui.status
    assert "rebuild" not in ui.status
    native.search_weather_cities.assert_called_once()
    host.schedule_ui_callback.assert_called_once()


def test_label_field_and_units_change_locally_without_resetting_radar_route_or_camera() -> None:
    ui, native, _, _, provider, _ = component()
    ui.enabled = True
    ui._complete(0, weather(), None)
    assert native.set_city_weather.call_args.args[0]["features"][0]["properties"]["value"] == "32°F"
    ui.select(kind="wind", hours=24, period="future")
    assert (
        native.set_city_weather.call_args.args[0]["features"][0]["properties"]["value"] == "10 mph"
    )
    ui.select(kind="precipitation", hours=2)
    feature = native.set_city_weather.call_args.args[0]["features"][0]
    assert feature["properties"]["value"] == '2.00"'
    assert feature["properties"]["name"] == "Detroit"
    assert feature["geometry"]["coordinates"] == [-83.05, 42.33]
    provider.hourly.assert_not_called()
    native.set_camera.assert_not_called()
    native.set_weather_field.assert_not_called()
    native.set_weather_radar.assert_not_called()
    native.set_route_weather.assert_not_called()


def test_late_previous_viewport_weather_cannot_replace_current_labels() -> None:
    ui, native, _, _, _, _ = component()
    ui.enabled = True
    ui._visible = True
    ui._generation = 2
    with patch.object(ui, "refresh") as refresh:
        ui._complete(1, weather(), None)
        assert ui._weather == ()
    refresh.assert_called_once()
    native.set_city_weather.assert_not_called()


def test_off_and_closed_reject_late_weather_and_clear_labels() -> None:
    ui, native, _, _, provider, source = component()
    ui.set_enabled(False)
    ui._complete(0, weather(), None)
    assert ui._weather == ()
    assert native.set_city_weather.call_args.args[0]["features"] == []
    ui.close()
    ui._complete(ui._generation, weather(), None)
    provider.close.assert_called_once()
    source.close.assert_called_once()


def test_failed_refresh_clears_stale_numbers_and_stops_playback() -> None:
    ui, native, _, _, _, _ = component()
    ui.enabled = True
    ui._visible = True
    ui._complete(0, weather(), None)
    ui.set_playing(True)
    ui._complete(0, (), "no connection")
    assert not ui.playing and ui._weather == ()
    assert "unavailable" in ui.status
    assert native.set_city_weather.call_args.args[0]["features"] == []


def test_history_plays_toward_now_but_precipitation_accumulations_grow() -> None:
    ui, _, _, _, _, _ = component()
    ui.enabled = True
    ui._visible = True
    ui._complete(0, weather(), None)
    ui.select(hours=24)
    ui.set_playing(True)
    generation = ui._play_generation
    ui._advance(generation)
    assert ui.hours == 23
    ui.select(kind="precipitation", hours=1)
    ui._advance(generation)
    assert ui.hours == 2
    ui.hide()
    ui._advance(generation)
    assert not ui.playing and ui.hours == 2


def test_queued_old_playback_tick_does_not_run_after_play_pause_play() -> None:
    ui, _, _, host, _, _ = component()
    ui.enabled = True
    ui._visible = True
    ui._complete(0, weather(), None)
    ui.set_playing(True)
    old_tick = host.schedule_ui_callback.call_args.args[1]
    ui.set_playing(False)
    ui.set_playing(True)
    old_tick()
    assert ui.hours == 1


def test_cached_viewport_does_not_make_another_api_request_and_ignores_old_reply_ids() -> None:
    ui, _, _, _, _, source = component()
    ui.enabled = True
    ui._complete(0, weather(), None)
    ui._pending_id = 3
    source.poll.side_effect = [(2, (WeatherCity("Old", 1, 2),)), (3, (CITY,)), None]
    with patch.object(ui, "refresh") as refresh:
        ui._drain_cities()
        assert ui._cities == (CITY,)
        assert ui._weather == weather()
    refresh.assert_not_called()


def test_missing_city_names_provide_zoom_hint_and_clear_overlay() -> None:
    ui, _, _, _, _, source = component()
    ui.enabled = True
    ui._pending_id = 1
    source.poll.side_effect = [(1, ()), None]
    ui._drain_cities()
    assert "zoom out" in ui.status


def test_hourly_caption_includes_selected_period_and_precipitation_window() -> None:
    ui, _, sink, _, _, _ = component()
    ui._anchor = ANCHOR
    ui.publish()
    assert "1h ago" in city_time_label(sink.city_state)
    ui.select(hours=24, period="future", kind="precipitation")
    assert "24h total" in city_time_label(sink.city_state) and "→" in city_time_label(
        sink.city_state
    )


def test_city_reply_validation_drops_invalid_coordinates_and_duplicates() -> None:
    good = {"name": "Detroit", "latitude": 42.33, "longitude": -83.05}
    reply = decode_city_result(
        {
            "request_id": 1,
            "cities": [
                good,
                good,
                dict(good, latitude=float("nan")),
                dict(good, longitude=181),
                dict(good, name=""),
            ],
        }
    )
    assert reply == (1, (RawWeatherCity(CITY.name, CITY.latitude, CITY.longitude),))
    assert decode_city_result({"request_id": True, "cities": [good]}) is None


def test_hidden_navigation_cannot_publish_city_numbers_over_the_home_map() -> None:
    ui, native, _, _, _, _ = component()
    ui.enabled = True
    ui._complete(0, weather(), None)
    ui.hide()
    assert native.set_city_weather.call_args.args[0]["features"] == []
    ui._complete(0, weather(), None)
    assert native.set_city_weather.call_args.args[0]["features"] == []
    ui.show()
    assert native.set_city_weather.call_args.args[0]["features"]


def test_controller_publishes_si_values_and_radian_coordinates_to_any_ui() -> None:
    from math import radians

    ui, _, sink, _, _, _ = component()
    ui.enabled = True
    ui._complete(0, weather(), None)
    point = sink.city_state.points[0]
    assert point.value_si == 273.15
    assert point.position.latitude_rad == radians(CITY.latitude)
    ui.select(kind="wind", hours=1)
    assert sink.city_state.points[0].value_si == 16.09344 / 3.6
    ui.select(kind="precipitation", hours=2)
    assert sink.city_state.points[0].value_si == 0.0508
