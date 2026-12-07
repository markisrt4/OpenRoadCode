# Navigation Controller

Home/Work installer setup and TOML compatibility are described in
[saved destinations](../../docs/saved_destinations.md). DestinationSetupController
resolves local address candidates through a supplied geocoder and saves only
confirmed SI positions. The default MapFavorites store overlays user TOML while
retaining existing JSON favorites.

The `controllers.navigation` package converts motion-sensor measurements into
a higher-level vehicle motion state. `NavigationController` provides:

- Relative heading in degrees
- Filtered pitch and roll in degrees
- Raw acceleration in meters per second squared
- Gravity-compensated linear acceleration in meters per second squared
- Raw angular velocity in radians per second
- A timestamp for each sample

The controller owns sampling, timing, lifecycle, and state creation. Orientation
math is delegated to an `OrientationEstimatorIf`, allowing different sensor
combinations and estimation algorithms without changing the controller.

## Controller Implementations

Applications should depend on `NavigationControllerIf`.

- `NavigationController` processes live motion and an optional position source.
- `NavigationControllerStub` provides deterministic in-memory state for demos
  and UI development.
- `SimulatedNavigationController` provides changing attitude, acceleration,
  angular velocity, and GPS data for interactive development without hardware.
- `UnconfiguredNavigationController` reports `is_available == False`, exposes
  a reason through `status_message`, and raises for navigation operations
  rather than fabricating position or motion.

All implementations expose the same lifecycle, heading reset, stationary
calibration, position update, and state-reading contract.

The multi-screen terminal frontend selects the simulator with no sensor,
gpsd, or serial dependencies:

```bash
venv/bin/python -m apps.carTui.main --demo
```

## Adapters

`NavigationController` depends on navigation-facing interfaces rather than
hardware drivers:

<div class="forge-diagram-legend orc-diagram-legend" aria-label="Architecture diagram legend">
  <strong>Diagram key</strong>
  <span><i class="orc-legend-swatch orc-legend-app"></i>App / UI</span>
  <span><i class="orc-legend-swatch orc-legend-service"></i>Service / runtime</span>
  <span><i class="orc-legend-swatch orc-legend-controller"></i>Controller / domain</span>
  <span><i class="orc-legend-swatch orc-legend-message"></i>Messaging / contract</span>
  <span><i class="orc-legend-swatch orc-legend-adapter"></i>Protocol / hardware</span>
  <span><i class="orc-legend-swatch orc-legend-external"></i>External / input</span>
</div>

```mermaid
flowchart LR
    mpu["Mpu6050Imu"] --> mpuAdapter["Mpu6050NavigationAdapter"] --> navIf["NavigationSensorIf"]
    androidImu["AndroidImu"] --> androidNav["AndroidNavigationSensor"] --> navIf
    mag["AndroidMagnetometer"] --> magAdapter["AndroidMagnetometerAdapter"] --> magIf["MagnetometerSourceIf"]
    gps["GpsReader"] --> gpsAdapter["GpsdPositionSource"] --> posIf["PositionSourceIf"]

    classDef orcApp fill:#dbeafe,stroke:#2563eb,color:#172554;
    classDef orcService fill:#ede9fe,stroke:#7c3aed,color:#2e1065;
    classDef orcController fill:#dcfce7,stroke:#16a34a,color:#14532d;
    classDef orcMessage fill:#ffedd5,stroke:#ea580c,color:#7c2d12;
    classDef orcAdapter fill:#fee2e2,stroke:#dc2626,color:#7f1d1d;
    classDef orcExternal fill:#f3f4f6,stroke:#6b7280,color:#1f2937;
    class mpu,androidImu,mag,gps orcExternal;
    class mpuAdapter,androidNav,magAdapter,gpsAdapter orcAdapter;
    class navIf,magIf,posIf orcMessage;
```

`Mpu6050NavigationAdapter` converts the MPU-6050 acceleration and angular
velocity readings into a normalized `MotionSample`. `AndroidNavigationSensor`
performs the same role for Android accelerometer and gyroscope data while also
rotating Android device-frame vectors into the canonical OpenRoadCode vehicle
frame. Other motion sensors can provide their own `NavigationSensorIf`
adapters.

`AndroidMagnetometerAdapter` similarly rotates Android magnetometer samples
into the vehicle frame before exposing them through `MagnetometerSourceIf`.
Hardware-facing Android classes intentionally remain in the Android device
frame; navigation-facing adapters own the mounting transform.

`GpsdPositionSource` converts asynchronous `GpsData` reports into normalized
`PositionState` updates. `BrowserPositionSource` receives the browser
Geolocation API through a local HTTP relay and produces the same state type.
Position input is optional.

The navigation service wraps live Android/gpsd sources with
`RoutePlaybackPositionSource`, implementing `PositionSourceIf` and
`RouteSimulationIf`. It keeps the receiver running and selects either live
reports or `SimulatedPositionSource` route playback for downstream delivery.
Stop/cancel/arrival/restart restores normal input; generation checks reject late
reports from replaced playback or an earlier source lifecycle. This adapter
contains no GUI or bridge simulation configuration. See the
[service README](../../services/navigation/README.md#local-route-playback).

CarUi and the navigation service decorate live providers with
`PersistentPositionSource`. It publishes
a recent last-known fix immediately at startup, then replaces it with live
updates. Only valid live 2D/3D fixes are stored through `PositionSnapshotCache`
and the generic `controllers.cache` storage layer. Version 2 stores coordinates in radians and normalizes receive timestamps to UTC.
The reader converts known degree-based version 1 snapshots and removes
malformed or unsupported entries. Restored states have
`is_cached == True`; speed, course, and satellite counts are not restored.

The default snapshot path and maximum age are:

```text
~/.cache/openroadcode/position
86400 seconds (24 hours)
```

The navigation service reads `[position_cache]` from `config/runtime.toml`.
Cached fixes provide initial map and display context only: route origins and
active guidance require a live fix. Override CarUi independently with
`CARUI_POSITION_CACHE_DIRECTORY` and
`CARUI_POSITION_CACHE_MAX_AGE_SECONDS`, or disable persistence with
`CARUI_POSITION_CACHE=0`.

Desktop host-location permission is exposed through a controller-owned Settings
state/request contract. If the browser-position endpoint is unavailable, the
controller offers semantic recovery rather than exposing an operator command.
The launcher adapter asks the restricted localhost service-manager API to restart
`openroadcode-navigation`, waits for the endpoint, and then opens the normal
browser permission page. Widgets never access HTTP, systemd, or runit directly.

## Orientation Estimators

`ComplementaryOrientationEstimator` is the current default. It supports
six-axis sensors such as the MPU-6050 by combining accelerometer tilt with
integrated gyroscope motion.

Because that estimator has no absolute reference, its heading starts at zero
and drifts over time. This is a limitation of the default estimator, not of
`NavigationController`.

Future estimators can implement `OrientationEstimatorIf` and incorporate
additional inputs such as:

- A magnetometer
- GNSS course while moving
- Vehicle heading data
- A sensor with onboard orientation fusion

Pass a different estimator with `orientation_estimator=`. An estimator may own
and manage any additional sensor dependencies it needs through its `start()`
and `stop()` methods.

## Coordinate Convention

The orientation math assumes a right-handed vehicle coordinate frame with:

- Positive X pointing forward
- Positive Y pointing to the left
- Positive Z pointing up

With this mounting, positive pitch raises the front, positive roll lowers the
right side, and positive heading rotation is around the Z axis. A differently
mounted sensor should be transformed into this coordinate system before its
measurements reach the controller.

Android sensors report in the Android device coordinate frame. The default
OpenRoadCode phone mounting convention is portrait orientation, screen facing
up, with the top of the phone pointing toward the front of the vehicle. Under
that mounting, Android vectors are transformed as:

```text
vehicle_x =  android_y
vehicle_y = -android_x
vehicle_z =  android_z
```

`AndroidNavigationSensor` applies this transform to acceleration and angular
velocity, and `AndroidMagnetometerAdapter` applies it to magnetic-field data.
If the phone is mounted differently, the adapter transform must be changed or
made configurable rather than compensating for the mounting in UI code.

Public IMU telemetry also carries a `frame_id`. Raw Android sensor telemetry may
therefore be published as `android_device` without pretending it is already in
vehicle coordinates. Consumers that require vehicle-relative IMU data use
`normalize_imu_to_vehicle()`: `vehicle` messages pass through unchanged,
`android_device` messages receive the transform above, and world-frame IMU
messages are rejected because conversion from ENU/NED to vehicle coordinates
requires orientation information.

## Usage

```python
from controllers.navigation import (
    Mpu6050NavigationAdapter,
    NavigationController,
)
from hardware_io.imu import Mpu6050Imu


sensor = Mpu6050NavigationAdapter(Mpu6050Imu())
navigation = NavigationController(sensor=sensor)
navigation.start()

try:
    state = navigation.read_state()

    print(
        f"heading={state.heading_deg:.1f}° pitch={state.pitch_deg:.1f}° roll={state.roll_deg:.1f}°"
    )
    print(f"acceleration={state.acceleration_mps2}")
finally:
    navigation.stop()
```

To include the existing gpsd source:

```python
from controllers.navigation import (
    GpsdPositionSource,
    Mpu6050NavigationAdapter,
    NavigationController,
)
from hardware_io.gps import GpsReader
from hardware_io.imu import Mpu6050Imu


navigation = NavigationController(
    sensor=Mpu6050NavigationAdapter(Mpu6050Imu()),
    gps_source=GpsdPositionSource(GpsReader()),
)
```

When GPS has published a report, it is included in the navigation state:

```python
state = navigation.read_state()

if state.gps is not None and state.gps.has_fix:
    print(state.gps.latitude_deg, state.gps.longitude_deg)
    print(state.gps.speed_mps, state.gps.course_deg)
```

`GpsState.received_at` identifies when the navigation adapter received the
report, allowing consumers to reject stale GPS data.

`PositionState` is the provider-neutral name. `GpsState` remains available as
a compatibility alias for existing consumers.

Call `read_state()` at a steady interval. The filter accounts for elapsed
time, but consistent sampling produces better results.

Use `reset_heading()` to establish a new relative heading:

```python
navigation.reset_heading()
```

`acceleration_mps2` is the raw sensor acceleration and includes gravity.
`linear_acceleration_mps2` subtracts the gravity vector estimated from the
current pitch and roll. The compensated value is only as accurate as the
orientation estimate, sensor calibration, and mounting alignment.

## Stationary Calibration

After starting the controller, keep the sensor and vehicle still and collect a
stationary calibration:

```python
navigation.start()
calibration = navigation.calibrate_stationary()
```

The default calibration averages 100 samples. It estimates gyroscope zero-rate
bias and normalizes the stationary accelerometer magnitude to standard gravity.
The raw acceleration remains available for diagnostics; calibration is applied
to orientation, angular velocity, and linear acceleration calculations.

Calibration cannot distinguish every accelerometer-axis bias from an unknown
mounting angle. For best results, mount the sensor rigidly, avoid vibration
during calibration, and perform a more complete multi-position calibration if
higher accuracy is eventually required.

## Component Test

The navigation component test runs the full path from the MPU-6050 hardware
driver through `NavigationController` and the default complementary estimator.
Run it from the project root:

```bash
python3 -m controllers.navigation.component_test.navigation_cli
```

The CLI displays heading, pitch, roll, acceleration, and angular velocity every
0.1 seconds. Press `Ctrl+C` to stop it.

Read one state and exit:

```bash
python3 -m controllers.navigation.component_test.navigation_cli --once
```

Use a different I2C address or sample interval:

```bash
python3 -m controllers.navigation.component_test.navigation_cli \
    --address 0x69 \
    --interval 0.2
```

The default estimator can also be tuned with
`--filter-time-constant SECONDS`. A larger value trusts short-term gyroscope
motion longer; a smaller value corrects pitch and roll toward accelerometer
tilt more quickly:

```bash
python3 -m controllers.navigation.component_test.navigation_cli \
    --filter-time-constant 1.0
```

Run the CLI with `--help` for all options. The heading shown by this test is
relative because the default estimator does not yet use an absolute heading
source.

If gpsd is already running, include its latest state in the output:

```bash
python3 -m controllers.navigation.component_test.navigation_cli --gps
```

Use `--gps-host` and `--gps-port` for a non-default gpsd endpoint.

## Position Integration

Applications and controllers consume `PositionSourceIf`, independently of how
the position was obtained. The `gpsd` connection remains in `hardware_io.gps`,
while `GpsdPositionSource` adapts its reports. `BrowserPositionSource` provides
the same contract from browser geolocation.

GPS can contribute:

- Position and altitude
- Ground speed
- Course over ground while the vehicle is moving
- A low-frequency correction for drifting relative heading

Course over ground is not the same as the direction the vehicle is facing. It
is unreliable while stopped or moving very slowly, and it can differ from
vehicle heading during reversing or sideways motion. For that reason, GPS
course should be treated as a conditional fusion input rather than replacing
the orientation estimator.

`GpsdPositionSource` adds normalized position/course state to
`NavigationState`. A later GPS-aware `OrientationEstimatorIf` can use valid,
sufficiently fast course updates for drift correction; the current default
estimator intentionally does not fuse GPS course into heading yet.

## Navigation places ownership

The ORC composition layer constructs `NavigationPlacesFactory`, which shares
`MapFavorites` and the platform action executor and creates a fresh POI search
session for each mounted view. `NavigationPlacesController` adapts those resources
to `ui.navigation.navigation_places_request_handler_if.NavigationPlacesRequestHandlerIf`.
Views receive only contract values and semantic operations. They do not construct
favorites caches, renderer subscriptions, or Android launchers.

`MapFavorite` is defined under the UI contract and re-exported from the historical
`map_favorites` module for backend compatibility. Session close invalidates results,
clears pending selections, and releases its source exactly once. Composition also
closes surviving sessions during application shutdown or failed initialization.

### Offline POI search availability

POI search honors `OPENROADCODE_DATA_ROOT` when set. Termux otherwise uses
`$XDG_DATA_HOME/openroadcode` (default `~/.local/share/openroadcode`). Linux
uses the installed `/srv/openroadcode` search database when present, then the
XDG data directory. Resolution occurs when opening the database, rather than
at module import. The expected file is `maps/search/openroadcode-search.sqlite`.
A missing, unreadable, or incompatible database produces a POI search unavailable
status through `PoiSearchResult.error`; it does not stop UI event polling or
claim there are no nearby results. A subsequent search retries opening a missing
database, allowing recovery after installing the data.

POI search results show a gold hover glow with a mouse or trackpad. Category
badges/icons keep their existing colors; the hovered place name gets a brighter
halo. Clearing POIs, dragging, or leaving the map removes the glow. Tapping or
clicking still opens the existing place popup. Hover is renderer presentation
using existing marker identities, with no controller or UI contract changes.
Rebuild the native renderer after pulling this update to enable it.

Changing light/dark mode releases an embedded map screen before rebuilding its
host widgets, then attaches the renderer to the new host. The map runtime also
stops an existing renderer when its parent window changes and forgets stopped
host IDs. This prevents a live process from remaining attached to a destroyed
window. Returning to Navigation manually is no longer required to restore it.
Theme/remount regression tests cover lifecycle ordering and obsolete hosts.

## Earth, GPS and POI diagnostics

`navigation.earth.*` records browser/camera requests, bridge installation and
delivery failures/recovery; `navigation.earth` records waiting/ready, follow and
tracking transitions. Routine ticks remain DEBUG. `ORC_EARTH_TRACE=1` now emits a
sanitized DEBUG bridge sample instead of printing GPS coordinates.

`navigation.poi` correlates searches with offline database failures/recovery and
accepted viewport results. `navigation.poi.actions` carries operation IDs through
action workers and records discarded completions after close.
`navigation.earth.exploration` records the ordinary browser launch boundary.
`navigation.gps` retains operation IDs in its reader thread and reports connection
and reader lifecycle plus read/callback failures without raw gpsd reports.

New records exclude coordinates, place names/IDs, database paths, URLs, browser
endpoints and exception messages. See the
[device validation guide](../../common/logging/DEVICE_VALIDATION.md).


## Flight session ownership

`navigationforge.tracked_object_session.TrackedObjectSession` selects a source
and object and returns a fresh target estimate. Forge owns geographic camera
poses, local NED orientation, interpolation, bounded prediction, and optional
aviation attitude estimation. OpenRoadCode owns selection, receiver adaptation,
camera precedence, renderer commands, and lifecycle. Virtual flight uses a
monotonic clock and ellipsoidal altitude. Live traffic deduplicates source
timestamps and stamps new observations on a local monotonic seconds clock.
GNSS height is preferred. If the feed provides only unreferenced altitude, the
traffic chase camera uses it as an approximate renderer height.

```mermaid
flowchart LR
    receiver[SDRForge snapshot] --> adapter[OpenRoadCode ADS-B adapter]
    adapter --> tracking[Forge tracked object session]
    tracking --> camera[Forge chase pose]
    simulator[Virtual flight controller] --> camera
    camera --> cesium[OpenRoadCode Cesium adapter]
    provider[Valhalla controller] --> guidance[Forge route guidance]
    guidance --> ui[OpenRoadCode guidance presentation]
```

Arrows show data flow. Camera position and offsets use meters. Camera heading
is clockwise from true north, pitch is positive upward, and orientation angles
are radians. Existing MapLibre follow remains owned by its renderer runtime.

The `forge-runtime` dependency group in `pyproject.toml` declares the sole
Forge revision. Installation, synchronization, quality setup, and startup use
the shared `scripts/dependency_revisions.py` verifier against that declaration.

On Raspberry Pi, exercise real GPSD and IMU acquisition, calibration, fix
loss and recovery, camera follow and manual override, and live ADS-B overlay
updates. Android and Termux acceptance also requires device permissions,
native bridge and Termux location acquisition, and a real display.

### Virtual flight on Raspberry Pi 5

Run these commands from the OpenRoadCode checkout in a Raspberry Pi OS desktop
session. Review the plan before provisioning the same options.

```sh
git switch feature/flight-camera
git pull --ff-only
git rev-parse HEAD
./scripts/installers/host_setup.sh --target rpi5 --feature navigation --feature cesium --feature adsb --with-gpsd-service --show-plan
./scripts/installers/host_setup.sh --target rpi5 --feature navigation --feature cesium --feature adsb --with-gpsd-service
./runOrcUi
```

Open Navigation, select **3D map**, and start virtual flight. Touch buttons
set turn, climb, and speed. **Level** clears turn and climb. With the map
focused, use arrow keys, **+**, **−**, **X** to level, **C** to switch cameras,
**Space** to pause or resume, **R** to reset, and **Esc** to stop. The aircraft
starts at 1,500 m ellipsoid height over the latest position or the 3D view
destination. Terrain clearance and collision physics are outside this model.

Record the output of the following commands before flight, every five minutes
during a 60-minute session, and after shutdown. Use the ORC System Diagnostics
view for process CPU and memory comparisons. The application log records
`virtual_flight.timing` roughly every ten seconds with simulation rate, browser
delivery rate, maximum camera command latency, and estimated missed update slots.
Delivery measures browser acknowledgement, while actual display responsiveness
requires observation on the touchscreen.

```sh
git switch feature/flight-camera
xrandr --current
vcgencmd measure_temp
vcgencmd get_throttled
free -m
ps -eo pid,ppid,pcpu,rss,comm --sort=-rss | head -25
systemctl status gpsd.socket gpsd.service --no-pager
gpspipe -w -n 10
lsusb
```

- Confirm landscape 1280×720 and check that every flight control is visible,
  reachable by touch, and produces the expected instrument response.
- Exercise cockpit, chase, and free-look. Check for jumps, sustained lag,
  blank tiles, clipping, and unintended camera changes.
- Pause for 30 seconds, resume, reset, and stop. Confirm no motion or catch-up
  while paused and confirm the live fix controls the map after stopping.
- Check the live GPS feed during flight. Return to MapLibre and verify that the
  ADS-B receiver and its aircraft overlay still update with the receiver enabled.
  In the 3D view, verify that orange traffic markers and the cyan virtual
  aircraft move independently. Switching the receiver off should clear traffic.
- Close the embedded browser mid-flight. Verify MapLibre fallback and confirm
  that a fresh flight can start after reopening the 3D view.
- After the soak, compare temperature, throttling flags, CPU, and RSS with the
  baseline. Exit with the application power menu and verify that its Chromium
  and renderer child processes exit.
