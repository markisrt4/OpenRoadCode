# OpenRoadCode migration to libNavigationForge

Audit revisions: [OpenRoadCode `d66a115`](https://github.com/markisrt4/OpenRoadCode/tree/d66a11546190727a20a3451830ff7e56245df0ec)
and [libNavigationForge `4d72114`](https://github.com/markisrt4/libNavigationForge/tree/4d72114cda3f6f62634d88a32cb40a79f6fc68a0).

At the audit baseline, OpenRoadCode had no `navigationforge` imports. Both
repositories therefore contain implementations in the areas below. A library
implementation can replace ORC logic once the existing entry points delegate
to it and the behavior required by their callers is verified.

## Hardware and navigation solution

The ORC navigation service composition root selects GPS and motion sources
from runtime profiles and config. It can choose gpsd, the Android bridge,
browser positions, simulated sources, or an MPU6050 IMU as applicable. Keep
device selection, permissions, connection and retry, calibration sampling
cadence, and runtime lifecycle in ORC. Keep the existing route playback,
position cache, and host-location permissions wired at composition.

Pass normalized body-axis acceleration and angular velocity, elapsed sample
time, a timestamp, the latest eligible position, and ground motion into
`InertialEstimator`. The library already accepts these values through
`InertialSample`, `PositionState`, and `GroundMotionState`. Neither a new
hardware interface nor a second navigation daemon is necessary for this slice.
Use the existing source interfaces or small adapters at ORC's composition
boundary where callback types differ.

ORC can retain `NavigationController` as its lifecycle and compatibility
adapter. On calibration, ORC collects samples and calls the library's
`calibrate_stationary`, then restarts the estimator with the resulting bias
and preserves the current sample-time and heading reset behavior. Keep
ORC's degraded mode when an IMU is unavailable, including GPS-course fallback
and sensor reconnection. The library's estimator requires a valid motion
sample. Preserve body-axis mapping, timestamps, units, sample selection,
and distinctions between raw and corrected vectors across the adapter.

The estimator produces an in-process result. ORC adapts it to existing
telemetry contracts and publishes through the same ZeroMQ service. Off Road
and the other subscribers continue using the existing topics. Valhalla route
requests continue through ORC's configured localhost HTTP client.

## Overlap and removal criteria

| Area | ORC implementation | Library implementation | Criteria for removing duplicate logic |
| --- | --- | --- | --- |
| Inertial solution | `controllers/navigation/navigation_controller.py`, `complementary_orientation_estimator.py`, `motion_calibration.py` | `inertial.py`, `complementary_orientation_estimator.py`, `motion_calibration.py` | Preserve the configured filter time constant, device frame mapping, heading reset, calibration cadence, retries and degraded output. Compare replayed raw and derived vectors and heading behavior before removing ORC math. |
| Positions and ground motion | `controllers/navigation/fallback_position_source.py`, source/state interfaces and GPS adapters | `fallback_position_source.py`, `gnss.py`, `position_source_if.py`, `ground_motion_source_if.py`, `navigation_state.py` | Live GPS/browser fallback delegates eligibility and source arbitration to the library. The ORC adapter converts coordinates to radians for selection and forwards the original degree-based snapshot. ORC owns provider setup, browser permission and suspension, cache policy, and the separate host-position override in `NavigationController`. |
| Simulation and playback | `route_playback_position_source.py`, simulated navigation and motion sources | `route_playback_position_source.py`, `simulated_navigation.py`, simulated position and ground-motion sources | Adapt ORC route results to library geometry. Preserve live receiver operation during playback, clean shutdown, and return to fresh live reports. Compare the supported simulation profiles and defaults before replacing any source. |
| Guidance and sessions | `controllers/route_guidance/`, `controllers/navigation_session/`, route GeoJSON mapping | `route_guidance.py`, `reroute_policy.py`, `navigation_session.py`, `route_geometry.py`, `route_geojson.py` | Preserve arrival and off-route hysteresis, reroute cooldown, replacement callbacks and published guidance. The service owns session scheduling, cancellation and publication. |
| Valhalla client behavior | `controllers/route_planning/valhalla_route_planning_controller.py`, `controllers/navigation/valhalla_speed_limit_provider.py` | `valhalla.py`, `valhalla_provider.py`, `valhalla_speed_limit.py` | Inject ORC's existing HTTP client. Adapt degree/mile models to radians/meters at the boundary, carry ORC's operation IDs and logging, preserve startup status probing, and verify maneuvers and unknown posted limits. |
| Offline destination lookup | `controllers/geocoding/sqlite_geocoder.py` used by the navigation service | `sqlite_geocoder.py` and `geocoding.py` | The navigation service delegates exact address and place lookup to libNavigationForge. ORC returns degree-based coordinates, disables lookup when the database is missing, and propagates SQLite errors. The separate `controllers/navigation/sqlite_geocoder.py` supports ranked candidates, street fallback and postcode context for UI and appointments. That richer geocoder still has ORC callers. |
| Journey estimates | `controllers/navigation/appointment_journey.py`, `appointment_route_estimator.py` | `journey_eta.py` | Delegate route-duration and time arithmetic while preserving exact-address selection, ambiguous-result handling, calendar selection, caching and reminders. Verify repeated estimates retain the existing cache behavior. |
| Valhalla native and graph builds | `.github/workflows/navigation-binaries.yml`, `development/containers/valhalla/`, Valhalla sections of the installer and map builder | Linux package workflow, `infrastructure/valhalla/`, `valhalla_graph.py` | Verify the matching pinned Linux artifact, preserve the combined ORC archive and release identity, and invoke the graph build on the same prepared PBF. The library requires a new graph directory, while ORC can rebuild an existing pack. Stage replacement and preserve the old graph on failure. Keep map pack assembly, service management, and the Termux native build path until their replacements are verified. |

## Proposed first slice

Pin a compatible libNavigationForge revision and delegate inertial sampling
calculations from the existing ORC navigation controller. Verify the same
inputs through the simulated service and replayed hardware samples, plus one
physical setup selected by the maintainer. Include synthetic pitched and
rolled samples, stationary calibration, heading reset, IMU loss and
recovery, and the existing GPS-only output. Standalone library tests cover the
algorithms. ORC tests should cover profile wiring, adapters, service outputs
and shutdown.

With live position fallback delegated, migrate offline service geocoding and
route-provider behavior at their existing entry points. Migrate route session
and playback after checking lifecycle and result parity. Treat native packaging and regional
graph assembly as separate consumer changes, and remove each duplicate only
after its consumers are switched over.

## Inertial integration

ORC's Linux and Termux Python installers consume the dependency pin in
`requirements-navigation.txt`. The Linux quality environment receives it
through `requirements-dev.txt`. The library requires Python 3.12 or later.
For an existing runtime environment, install the pinned requirements into
the same virtual environment that launches the navigation service.

`NavigationController` still selects the current position and ground-motion
reports from its configured sources and owns IMU startup, retry, shutdown,
and stationary sample collection. It sends normalized motion samples to
`InertialEstimator` and maps the library's result to ORC's degree-based
telemetry. The public ORC complementary estimator delegates to the library
while retaining the existing degree-based interface. The injected-estimator
adapter preserves compatibility with callers supplying their own estimator.

The component boundary preserves the existing message topics and layouts.
A GPS-only solution follows the existing ORC path while the IMU is unavailable.
The remaining audit rows describe follow-up migrations.
