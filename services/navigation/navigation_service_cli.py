# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Run the OpenRoadCode navigation telemetry and command service."""

from __future__ import annotations

import argparse
import logging
import math
import os
import sys
from pathlib import Path

from scripts.runtime_dependencies import require_dependencies

if __name__ == "__main__" and not {"-h", "--help"}.intersection(sys.argv[1:]):
    require_dependencies("libnavigationforge")

from navigationforge.route_playback_position_source import RoutePlaybackPositionSource
from navigationforge.route_simulation_if import RouteSimulationIf
from navigationforge.simulated_ground_motion_source import SimulatedGroundMotionSource
from navigationforge.simulated_position_source import SimulatedPositionSource

from common.logging.structured import configure_logging, event
from config.service_runtime_config import NavigationServiceRuntimeConfig, ServiceRuntimeConfigParser
from controllers.cache import PersistentCache
from controllers.geocoding.sqlite_geocoder import SqliteGeocoder
from controllers.navigation import (
    AndroidNavigationSensor,
    GpsdNavigationAdapter,
    Mpu6050NavigationAdapter,
    NavigationController,
    PersistentPositionSource,
    PositionSnapshotCache,
)
from controllers.navigation.android_position_source import AndroidPositionSource
from controllers.navigation.browser_position_source import BrowserPositionSource
from controllers.navigation.fallback_position_source import FallbackPositionSource
from controllers.navigation.simulated_navigation_sensor import SimulatedNavigationSensor
from controllers.route_planning.valhalla_route_planning_controller import (
    ValhallaRoutePlanningController,
)
from hardware_io.android import AndroidImu, AndroidSensorBridgeClient
from hardware_io.imu import Mpu6050Imu
from messaging.zeromq import ZeroMqPublisher
from protocols.valhalla.valhalla_http_client import ValhallaHttpClient
from services.navigation.navigation_runtime import NavigationRuntime

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUNTIME_CONFIG = PROJECT_ROOT / "config" / "runtime.toml"
NAVIGATION_PROFILE_DIR = PROJECT_ROOT / "config" / "profiles" / "navigation"
NAVIGATION_PROFILES = ("local", "remote", "simulated")
DEFAULT_RUNTIME_PROFILE = "local"


def _default_search_database() -> Path:
    configured = os.environ.get("OPENROADCODE_SEARCH_DATABASE")
    if configured:
        return Path(configured).expanduser()
    data_home = os.environ.get("XDG_DATA_HOME")
    root = Path(data_home).expanduser() if data_home else Path.home() / ".local" / "share"
    return root / "openroadcode" / "maps" / "search" / "openroadcode-search.sqlite"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Publish navigation telemetry and serve navigation commands."
    )
    parser.add_argument("--config", default=str(DEFAULT_RUNTIME_CONFIG))
    parser.add_argument(
        "--profile",
        choices=NAVIGATION_PROFILES,
        default=None,
        help=(
            "Navigation input profile. Defaults to OPENROADCODE_RUNTIME_PROFILE "
            f"or {DEFAULT_RUNTIME_PROFILE!r}."
        ),
    )
    parser.add_argument(
        "--search-database",
        default=str(_default_search_database()),
        help="Offline OpenRoadCode search database used for destination geocoding.",
    )
    return parser.parse_args()


def resolve_runtime_profile(requested: str | None = None) -> tuple[str, Path]:
    """Resolve the semantic navigation input profile to its TOML overlay."""
    profile = requested or os.environ.get(
        "OPENROADCODE_RUNTIME_PROFILE",
        DEFAULT_RUNTIME_PROFILE,
    )
    if profile not in NAVIGATION_PROFILES:
        raise ValueError(f"Unsupported navigation runtime profile: {profile}")
    return profile, NAVIGATION_PROFILE_DIR / f"{profile}.toml"


def _create_gps_reader(host: str, port: str):
    """Create the physical GPS reader without leaking it into composition tests."""
    from hardware_io.gps import GpsReader

    return GpsReader(host=host, port=port)


def _android_bridge_url(configured: str) -> str:
    """Allow the service manager to route Android input to a remote bridge."""
    return os.environ.get("OPENROADCODE_ANDROID_BRIDGE_URL", "").strip() or configured


def _build_motion_sensor(config: NavigationServiceRuntimeConfig):
    if config.imu.source == "simulation":
        return SimulatedNavigationSensor(profile=config.imu.simulation.profile)

    if config.imu.device == "android":
        client = AndroidSensorBridgeClient(base_url=_android_bridge_url(config.imu.bridge_url))
        return AndroidNavigationSensor(AndroidImu(client))

    if config.imu.device == "mpu6050":
        return Mpu6050NavigationAdapter(Mpu6050Imu(address=config.imu.address))

    raise ValueError(f"Unsupported IMU device: {config.imu.device}")


def _build_position_source(config: NavigationServiceRuntimeConfig, *, host_location_source=None):
    if config.gps.source == "simulation":
        simulation = config.gps.simulation
        return SimulatedPositionSource(
            profile=simulation.profile,
            latitude_rad=math.radians(simulation.latitude_deg),
            longitude_rad=math.radians(simulation.longitude_deg),
            speed_mps=simulation.speed_mps,
            course_rad=math.radians(simulation.course_deg),
        )

    if config.gps.source == "browser":
        return (
            host_location_source if host_location_source is not None else _browser_position_source()
        )

    if config.gps.device == "android":
        live_source = AndroidPositionSource(
            AndroidSensorBridgeClient(base_url=_android_bridge_url(config.gps.bridge_url))
        )
    elif config.gps.device == "gpsd":
        live_source = GpsdNavigationAdapter(_create_gps_reader(config.gps.host, config.gps.port))
    else:
        raise ValueError(f"Unsupported GPS device: {config.gps.device}")

    if _host_location_fallback_available():
        live_source = FallbackPositionSource(
            live_source,
            host_location_source
            if host_location_source is not None
            else _browser_position_source(),
        )
    return RoutePlaybackPositionSource(live_source)


def _host_location_fallback_available() -> bool:
    """Enable local browser location on Linux hosts with a desktop browser."""
    return (
        sys.platform == "linux"
        and not os.environ.get("TERMUX_VERSION")
        and not os.environ.get("PREFIX", "").startswith("/data/data/com.termux/")
    )


def _browser_position_source() -> BrowserPositionSource:
    # Loopback is deliberate: host geolocation requires a trustworthy origin,
    # and permission must be granted on the machine running the browser.
    port = int(os.environ.get("OPENROADCODE_BROWSER_POSITION_PORT", "8765"))
    return BrowserPositionSource(host="127.0.0.1", port=port)


def _build_ground_motion_source(config: NavigationServiceRuntimeConfig):
    if config.gps.source != "simulation":
        return None

    simulation = config.gps.simulation
    return SimulatedGroundMotionSource(
        profile=simulation.profile,
        speed_mps=simulation.speed_mps,
        course_rad=math.radians(simulation.course_deg),
    )


def build_controller(config: NavigationServiceRuntimeConfig, *, position_source=None):
    """Build the configured pre-publication navigation solution pipeline."""
    if config.solution.algorithm != "complementary_filter":
        raise ValueError(f"Unsupported navigation solution algorithm: {config.solution.algorithm}")

    if position_source is None:
        position_source = _build_position_source(config)

    return NavigationController(
        sensor=_build_motion_sensor(config),
        filter_time_constant_s=(config.solution.complementary_filter.time_constant_s),
        gps_source=position_source,
        ground_motion_source=_build_ground_motion_source(config),
    )


def build_route_planning_controller(
    config: NavigationServiceRuntimeConfig,
):
    """Build the configured optional route-planning capability."""
    route_config = config.route_planning

    if not route_config.enabled:
        return None

    if route_config.backend != "valhalla":
        raise ValueError(f"Unsupported route-planning backend: {route_config.backend}")

    client = ValhallaHttpClient(
        route_config.base_url,
        timeout_seconds=route_config.timeout_seconds,
    )
    return ValhallaRoutePlanningController(client)


def build_geocoder(database: str | Path):
    """Build offline geocoding when the deployed search database is present."""
    path = Path(database).expanduser()
    if not path.is_file():
        return None
    return SqliteGeocoder(path)


def main() -> int:
    args = parse_args()
    configure_logging()
    logger = logging.getLogger("navigation.lifecycle")
    profile, profile_path = resolve_runtime_profile(args.profile)
    system = ServiceRuntimeConfigParser(
        args.config,
        overlays=(profile_path,),
    ).load()
    config = system.navigation

    if not config.enabled:
        print("Navigation service disabled by runtime configuration")
        return 0

    host_location_source = (
        _browser_position_source() if _host_location_fallback_available() else None
    )
    position_source = _build_position_source(config, host_location_source=host_location_source)
    route_simulator = position_source if isinstance(position_source, RouteSimulationIf) else None
    if system.position_cache.enabled and config.gps.source != "simulation":
        position_source = PersistentPositionSource(
            position_source,
            PositionSnapshotCache(PersistentCache(system.position_cache.directory)),
            max_age_seconds=system.position_cache.max_age_seconds,
        )
    controller = build_controller(config, position_source=position_source)
    route_planning_controller = build_route_planning_controller(config)
    geocoder = build_geocoder(args.search_database)

    publish_source = config.publish.source
    publisher = ZeroMqPublisher(system.messaging.publisher_endpoint)

    runtime = NavigationRuntime(
        controller,
        publisher,
        source=publish_source,
        rate_hz=config.rate_hz,
        command_endpoint=config.command_endpoint,
        route_planning_controller=route_planning_controller,
        geocoder=geocoder,
        route_simulator=route_simulator,
        host_location_source=host_location_source,
    )

    print("OpenRoadCode navigation service")
    print(f"  input profile:     {profile}")
    print(f"  IMU source:        {config.imu.source}/{config.imu.device}")
    print(f"  GPS source:        {config.gps.source}/{config.gps.device}")
    print(f"  solution:          {config.solution.algorithm}")
    print(
        "  route planning:    "
        f"{config.route_planning.backend if config.route_planning.enabled else 'disabled'}"
    )
    print(f"  geocoding:         {'offline' if geocoder is not None else 'disabled'}")
    if geocoder is not None:
        print(f"  search database:   {Path(args.search_database).expanduser()}")
    print(f"  route simulation:  {'available' if route_simulator is not None else 'disabled'}")
    print(
        "  position cache:    "
        f"{'disabled' if not system.position_cache.enabled else f'{system.position_cache.max_age_seconds:g}s'}"
    )
    print(f"  telemetry ingress: {system.messaging.publisher_endpoint}")
    print(f"  command endpoint:  {config.command_endpoint}")
    print(f"  publish rate:      {config.rate_hz:g} Hz")
    print(f"  publish source:    {publish_source}")
    print("Ctrl+C to stop")

    event(
        logger,
        logging.INFO,
        "service.started",
        "Navigation service started",
        profile=profile,
        publisher_endpoint=system.messaging.publisher_endpoint,
        command_endpoint=config.command_endpoint,
    )
    try:
        runtime.run()
    except KeyboardInterrupt:
        pass
    except Exception:
        logger.exception("Navigation service failed", extra={"event": "service.failed"})
        raise
    finally:
        event(logger, logging.INFO, "service.stopped", "Navigation service stopped")
        runtime.close()
        publisher.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
