# EarthForge native integration

This independent executable links the installed EarthForge package, not ORC's
MapLibre SDK. It exercises the existing navigation data root, shared vector
streaming and native offscreen frame delivery. It does not replace the
production renderer or implement the ZeroMQ protocol.

Configure independently with:

```sh
cmake -S apps/map_renderer/earthforge_consumer -B /path/to/build \
  -DCMAKE_PREFIX_PATH=/path/to/earthforge/install
cmake --build /path/to/build
/path/to/build/orc-earthforge-consumer /path/to/navigation-data
```

Use an EarthForge installation with MapLibre, GeoJSON and Vector enabled,
including the public feature_stream.hpp header. Use its matching SDK runtime
environment. The probe uses a fixed Detroit camera and a 30-second deadline.
Acceptance of a snapshot does not certify geographic coverage or visual parity.
The production renderer remains unchanged until command and embedding parity.

## Direct window adapter preview

The `orc-earthforge-window` executable uses `EarthForgeAdapter` with a
GLFW-owned context and optional X11 parent supplied by
`OPENROADCODE_MAP_PARENT_WINDOW`. It uses the same EGL-first, native-context
fallback policy as the legacy renderer. Run with the navigation data root.
The window host outlives the adapter. This preview reuses the existing ZeroMQ command server and event publisher.
Supported commands: set_camera, set_center, set_zoom, set_bearing, set_pitch,
set_follow and set_position. Camera state is published at 4 Hz. Vehicle reports
use native entities with immediate sampling; prediction, smooth motion, custom
artwork, gestures, bounds fitting, routes, weather and POIs are not yet at parity.
Unsupported commands are logged once per command name. Attribution is console-only.
The window target additionally requires system RapidJSON, cppzmq, libzmq and spdlog.

Native motion now requires EarthForge revision 62a7320 or newer. Vehicle smoothing,
prediction, follow suspension, screen pan, mouse drag and wheel zoom use native
EarthForge controls. Bounds fitting, touch-specific gestures and custom artwork
remain pending. The preview is not yet production-qualified.

Bounds fitting and route, aircraft and POI overlay commands now use the existing
EarthForge ORC presentation adapter (EarthForge::ORC) and native Overlays.
Requires EarthForge ee1a9b2 or newer with ORC enabled. Bounds fitting resets
bearing and pitch to zero; fit_dataset remains unsupported. Overlay schema and
visual parity with production ORC payloads remain to be qualified.

Weather radar and field commands now queue native raster overlays. Requires
EarthForge 45ca04a or newer. HTTP(S) XYZ templates only, 256-pixel tiles;
changed raster requests rebuild the native style. Acceptance does not establish
network availability, tile freshness or successful presentation. Globe support
and incremental raster updates remain pending.

Dataset fitting uses declared regional MBTiles bounds; missing metadata rejects
fit_dataset without changing the camera. Ground projection and click picking
reuse EarthForge Scene. Click radius is approximate; source POI metadata,
weather-city queries, and elevated aircraft picking remain pending.
Requires EarthForge f4a17c2 or newer.

Wheel input uses MapView's scale curve. Double-click within 400 ms zooms in
one level (Shift zooms out). The first click still publishes a map click.
EarthForge CameraControls::zoom and CameraIf::set_view at 284d2b0 only
support immediate center zoom. Cursor anchoring and the MapLibre 500 ms
transition require additional EarthForge support.

Run the standalone gesture regression from this directory with
`c++ -std=c++20 pointer_input_test.cpp -o /tmp/orc-pointer-test && /tmp/orc-pointer-test`.
