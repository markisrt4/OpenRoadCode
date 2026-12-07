# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Protocol definitions for the native map renderer."""

from common.str_enum import StrEnum

MAP_RENDERER_COMMAND_TOPIC = "map.command"


class MapRendererCommand(StrEnum):
    """Commands supported by the native map renderer."""

    SET_CENTER = "set_center"
    SET_CAMERA = "set_camera"
    SET_AIRCRAFT_CAMERA = "set_aircraft_camera"
    SET_FOLLOW = "set_follow"
    SET_ZOOM = "set_zoom"
    SET_BEARING = "set_bearing"
    SET_PITCH = "set_pitch"
    PAN_SCREEN = "pan_screen"
    SET_ROUTE = "set_route"
    SET_ROUTE_WEATHER = "set_route_weather"
    SET_AIRCRAFT = "set_aircraft"
    SET_CITY_WEATHER = "set_city_weather"
    SEARCH_WEATHER_CITIES = "search_weather_cities"
    FIT_BOUNDS = "fit_bounds"
    FIT_DATASET = "fit_dataset"
    SET_POSITION = "set_position"
    SET_POI_FOCUS = "set_poi_focus"
    SET_WEATHER_RADAR = "set_weather_radar"
    SET_WEATHER_FIELD = "set_weather_field"
    SET_POI_RESULTS = "set_poi_results"
