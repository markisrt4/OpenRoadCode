# EarthForge native integration

## Package compatibility

The v0.1.0 reference commit is
`89a6ca62af2b61769acb72895c47cd84035611fb`.
The adapter requires the exact CMake package version and MapLibre, GeoJSON,
and Vector components and nlohmann_json 3.10+. Package version checking does not establish Git
provenance. Inspect EarthForgeProvenance.json next to EarthForgeConfig.cmake
for the revision, dirty state and SDK manifest hashes. A successful legacy
probe without revision metadata establishes compatibility only.

## Provision and install

Use a clean checkout of the release in a dedicated workspace. From that checkout:

```sh
git checkout --detach v0.1.0
test "$(git rev-parse HEAD)" = 89a6ca62af2b61769acb72895c47cd84035611fb
test -z "$(git status --porcelain)"
```

On Linux, provision the host dependencies and use the default container SDK
producer (Docker by default, or CONTAINER_ENGINE=podman):

```sh
unset EARTHFORGE_NATIVE
bash scripts/setup_host.sh --maplibre --xinput2 --install
bash scripts/setup_native.sh --maplibre
bash scripts/setup_native.sh --maplibre --verify
bash scripts/setup_native.sh --maplibre --qualify
```

On Termux, the SDK driver selects native provisioning automatically. Follow the
release host setup instructions for that platform and retain the same compiler
and flags throughout provisioning and compilation.

The released SDK contract requires matching adapter ABI metadata. A verified
container SDK is not automatically qualified for a different host toolchain.
If configuration rejects the host ABI, use a matching build environment or
stop for compatibility qualification; do not bypass SDK verification.

With the qualified toolchain, configure and install EarthForge:

```sh
cmake -S . -B build/orc-release -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
  -DEARTHFORGE_ENABLE_MAPLIBRE=ON \
  -DEARTHFORGE_ENABLE_GEOJSON=ON \
  -DEARTHFORGE_ENABLE_VECTOR_PACK=ON \
  -DEARTHFORGE_ENABLE_ORC=OFF \
  -DEARTHFORGE_ENABLE_XINPUT2=ON \
  -DCMAKE_INSTALL_PREFIX="$PWD/build/orc-install"
cmake --build build/orc-release
cmake --install build/orc-release
```

Keep the verified SDK archives at their original paths: the installed CMake
package references and checksums them. The install prefix alone is not a
self-contained SDK.

## Build the independent ORC adapter

From the OpenRoadCode checkout, set EARTHFORGE_INSTALL to the absolute install
prefix above. Use the same qualified toolchain and compatible system libraries.

```sh
cmake -S apps/map_renderer/earthforge_adapter -B build/earthforge-adapter \
  -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_PREFIX_PATH="$EARTHFORGE_INSTALL" \
  -DORC_EARTHFORGE_PYTHON=ON
cmake --build build/earthforge-adapter
```

Python bindings require Python development headers and pybind11 for the Python
interpreter used by ORC. Set Python3_EXECUTABLE and pybind11_DIR explicitly when
needed. Set ORC_EARTHFORGE_PYTHON=OFF for standalone native probes only.
This independent configure does not build or require ORC's legacy MapLibre
source tree. The parent renderer project still configures the legacy renderer.

Run the standalone probe with the existing navigation data root:

```sh
build/earthforge-adapter/orc-earthforge-probe /path/to/navigation-data
```

The probe uses a fixed Detroit camera and a 30-second deadline. Acceptance of a
snapshot does not certify geographic coverage or visual parity. The legacy
renderer remains available; full Linux in-process runtime qualification is
separate from successful compilation.

### Headless EGL qualification

For protocol tests install GoogleTest (Termux `pkg install googletest`,
Debian `sudo apt-get install libgtest-dev`). Configure the standalone adapter
with `-DORC_EARTHFORGE_TESTS=ON` and run
`ctest --test-dir build/earthforge-adapter --output-on-failure`.
Use separate build directories for different installed packages.

The probe uses surfaceless EGL. On Termux select the Vulkan ICD for Turnip
or the software Vulkan driver using the local Mesa installation. For example,
set TURNIP_ICD and SOFTWARE_ICD to the respective absolute ICD JSON paths.
Run from the checkout with NAVIGATION_DATA_ROOT set.

```sh
probe=build/earthforge-adapter/orc-earthforge-probe
for icd in "${TURNIP_ICD:?}" "${SOFTWARE_ICD:?}"; do
  env -u DISPLAY -u LIBGL_ALWAYS_SOFTWARE -u VK_ICD_FILENAMES \
    EGL_PLATFORM=surfaceless MESA_LOADER_DRIVER_OVERRIDE=zink GALLIUM_DRIVER=zink \
    VK_DRIVER_FILES="$icd" "$probe" "${NAVIGATION_DATA_ROOT:?}" || exit 1
done
```

Verify the selected renderer with Mesa diagnostics under the same environment.
Record the renderer string and require geography and frame acceptance on both
runs. Keep these overrides local to the probe. The window adapter requires X11.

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

Vehicle smoothing,
prediction, follow suspension, screen pan, mouse drag and wheel zoom use native
EarthForge controls. Bounds fitting, touch-specific gestures and custom artwork
remain pending. The preview is not yet production-qualified.

Route, aircraft and POI overlay commands use the application-owned
protocol adapter and native Overlays. Enable ORC_EARTHFORGE_TESTS for GTest parity.
The released package uses a local coordinate decoder until the public GeoJSON header is available.
Bounds fitting resets
bearing and pitch to zero; fit_dataset remains unsupported. Overlay schema and
visual parity with production ORC payloads remain to be qualified.

Weather radar and field commands now queue native raster overlays. HTTP(S) XYZ templates only, 256-pixel tiles;
changed raster requests rebuild the native style. Acceptance does not establish
network availability, tile freshness or successful presentation. Globe support
and incremental raster updates remain pending.

Dataset fitting uses declared regional MBTiles bounds; missing metadata rejects
fit_dataset without changing the camera. Ground projection and click picking
reuse EarthForge Scene. Click radius is approximate; source POI metadata,
weather-city queries, and elevated aircraft picking remain pending.

Wheel input uses MapView's scale curve. Double-click within 400 ms zooms in
one level (Shift zooms out). The first click still publishes a map click.
EarthForge CameraControls::zoom and CameraIf::set_view only
support immediate center zoom. Cursor anchoring and the MapLibre 500 ms
transition require additional EarthForge support.

Run the standalone gesture regression from this directory with
`c++ -std=c++20 pointer_input_test.cpp -o /tmp/orc-pointer-test && /tmp/orc-pointer-test`.
