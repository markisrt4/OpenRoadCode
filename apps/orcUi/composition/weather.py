# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Compose native Weather presentation and provider dependencies."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from apps.orcUi.frontend.tk.orc_ui_app import OrcUiApp
from apps.orcUi.theme_runtime import theme_bundle
from common.resource_cleanup import ResourceCleanup, close_resources
from common.units import UnitSystem, kelvin_to_celsius, kelvin_to_fahrenheit
from config.runtime_environment import android_bridge_url
from config.service_runtime_config import ServiceRuntimeConfigParser
from controllers.weather import (
    GpsdWeatherLocationProvider,
    OpenMeteoWeatherProvider,
    RadarPalette,
    RadarTileService,
    RainViewerRadarProvider,
    WeatherController,
    WeatherLocation,
    WeatherRadarController,
)
from controllers.weather.environmental_radar_injection_controller import (
    EnvironmentalRadarInjectionController,
)
from controllers.weather.providers.hrrr_radar_provider import HrrrRadarProvider
from controllers.weather.weather_screen_controller import WeatherScreenController
from frontends.tk.weather import WeatherScreen
from hardware_io.android import AndroidSensorBridgeClient
from services.navigation.navigation_service_cli import DEFAULT_RUNTIME_CONFIG


@dataclass(slots=True)
class WeatherComposition:
    """! @brief Own Weather presentation resources created by the composition root."""

    screen: WeatherScreen
    controller: WeatherController
    radar: WeatherRadarController
    radar_tiles: RadarTileService
    radar_injection: EnvironmentalRadarInjectionController
    screen_controller: WeatherScreenController

    _closed: bool = field(default=False, init=False)

    def close(self) -> None:
        """! @brief Release the resources owned by weather composition once.
        @param self Instance of WeatherComposition.
        """
        if self._closed:
            return
        self._closed = True
        close_resources(self.screen_controller.close, self.radar_tiles.close)

    def select_radar_source(self, forecast: bool) -> None:
        """! @brief Select observed radar or experimental NOAA HRRR CONUS forecasts.
        @param self Instance of WeatherComposition.
        @param forecast Whether the radar timeline shows forecast frames.
        """
        self.radar_injection.set_live_provider(
            HrrrRadarProvider() if forecast else RainViewerRadarProvider()
        )


def configure_weather(
    app: OrcUiApp,
    *,
    unit_system: Callable[[], UnitSystem] = lambda: UnitSystem.IMPERIAL,
    radar_palette: RadarPalette = RadarPalette.UNIVERSAL,
    on_weather_radio: Callable[[], None] | None = None,
    on_radar_map: Callable[[], None] | None = None,
    on_weather_status: Callable[[str], None] | None = None,
    map_renderer=None,
) -> WeatherComposition:
    """! @brief Compose GPS-backed Open-Meteo Weather with shared display preferences.
    @param app Integrated ORC shell receiving the screen or runtime binding.
    @param unit_system Display unit system. Incoming normalized values remain in SI units.
    @param radar_palette Identifier of the radar overlay's current color palette.
    @param on_weather_radio Open the configured NOAA receiver action.
    @param on_radar_map Callback handling the radar map request from the map controls.
    @param on_weather_status Receive a status update to display in the shell.
    @param map_renderer Renderer receiving map presentation and overlays.
    @return Weather controls, renderer wiring, and their owned cleanup.
    @exception ValueError No map renderer was supplied for radar.
    """
    with ResourceCleanup() as cleanup:
        runtime_config = ServiceRuntimeConfigParser(DEFAULT_RUNTIME_CONFIG).load()
        simulated_fix = runtime_config.navigation.gps.simulation
        fallback_location = WeatherLocation(
            latitude=simulated_fix.latitude_deg,
            longitude=simulated_fix.longitude_deg,
            name="Configured fallback",
            source="runtime-config",
        )
        controller = WeatherController(
            OpenMeteoWeatherProvider(timeout_seconds=5.0),
            network_allowed=lambda: app.online_mode.online,
            location_provider=GpsdWeatherLocationProvider(),
            fallback_location=fallback_location,
        )

        def publish_weather_status(state) -> None:
            if on_weather_status is None:
                return
            value = state.current.temperature_k
            if value is None:
                temperature = "--°"
            elif unit_system() is UnitSystem.IMPERIAL:
                temperature = f"{kelvin_to_fahrenheit(value):.0f}°F"
            else:
                temperature = f"{kelvin_to_celsius(value):.0f}°C"
            condition = state.current.condition_label.lower()
            symbol = (
                "⚡"
                if "thunder" in condition
                else "❄"
                if "snow" in condition
                else "☂"
                if "rain" in condition
                else "☀"
                if "clear" in condition
                else "☁"
            )
            on_weather_status(f"{symbol}  {temperature}")

        if map_renderer is None:
            raise ValueError("map_renderer is required for weather radar")
        radar_tiles = RadarTileService()
        cleanup.callback(radar_tiles.close)
        radar = WeatherRadarController(
            RainViewerRadarProvider(), map_renderer, palette=radar_palette, tile_service=radar_tiles
        )
        radar_injection = EnvironmentalRadarInjectionController(
            radar,
            bridge=AndroidSensorBridgeClient(
                base_url=android_bridge_url(
                    runtime_config.environmental.weather_simulation.bridge_url
                )
            ),
        )

        screen = WeatherScreen(
            app,
            theme_bundle=lambda: theme_bundle(app.theme_mode),
            unit_system=unit_system,
            on_weather_radio=on_weather_radio,
            on_radar_map=on_radar_map,
        )
        screen_controller = WeatherScreenController(
            app,
            controller,
            screen,
            publish_weather_status,
            online_allowed=lambda: app.online_mode.online,
        )
        cleanup.callback(screen_controller.close)
        screen_controller.bind_online_mode(app.online_mode)
        screen.set_weather_request_handler(screen_controller)
        app.register_screen("WEATHER", screen, before="VISION")
        composition = WeatherComposition(
            screen=screen,
            screen_controller=screen_controller,
            controller=controller,
            radar=radar,
            radar_tiles=radar_tiles,
            radar_injection=radar_injection,
        )
        cleanup.release()
        return composition
