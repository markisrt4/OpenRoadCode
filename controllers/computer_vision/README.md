# OpenRoadCode Computer Vision

The computer-vision layer consumes `CameraFrame` objects and publishes
presentation-neutral object detections. Camera ownership remains in
`hardware_io.camera`; perception does not open video devices directly.

The pinned dependency in `requirements-vision.txt` supplies the shared
`avforge_vision` contracts, camera providers, frame processor, pipeline,
model loader, detector, tracker and worker. Existing ORC module paths
preserve imports and attach structured logging. `VisionController` owns
activation, cancellation, camera profiles and UI delivery. It publishes
one processed frame for preview and optional background inference.
The application keeps the local weights path and Android Bridge status checks.

Linux video installations build the native extension with C++20, Python
development headers and CMake. Termux and non-video installations use
the portable package. Both require the shared contracts at startup.
Only the native build offers the optional native V4L2 source and accelerated
bounding-box association. See [camera selection](../../hardware_io/camera/README.md).
Re-run the installer when switching from a portable environment to native video.

The integrated Vision screen also supports a switchable navigation overlay with
typed maneuver direction, turn distance, road name, speed and GPS status. See
[navigation over live video](../../docs/vision_navigation_overlay.md) for timestamp
alignment, lifecycle behavior and device validation.

Live camera viewing and navigation overlays work without AI tracking/model
dependencies. Missing AI dependencies or failed model preparation leaves the
camera running, reports AI availability separately, and disables the AI control.
Camera-only mode does not start a perception worker or submit frames for inference.

## Debian/Ubuntu setup

Use the project setup script rather than installing dependencies by hand:

```bash
./development/debian/setup_camera_perception.sh
```

The script installs the Linux camera tooling (`v4l-utils`, OpenCV, Python venv
support), finds the active OpenRoadCode virtual environment or the repository
`venv`, creates `venv` if needed, and installs Ultralytics there. It finishes
with import checks and reports whether `/dev/video0` is present.

Activate the environment when needed:

```bash
source venv/bin/activate
```

## VM perception preview

Run the live preview with the default USB camera:

```bash
python -m controllers.computer_vision.component_test.perception_preview
```

The default configuration uses `/dev/video0`, 1920x1080 MJPEG capture at 30
FPS, the small `yolo11n.pt` model, 640-pixel inference input, and a confidence
threshold of 0.35. Ultralytics may download the model weights on the first run.

The preview displays detections for road-relevant COCO classes: person,
bicycle, motorcycle, car, bus, and truck. It also displays camera FPS, AI FPS,
inference latency, and the current object count. Press `q` or Escape to exit.

Useful overrides:

```bash
python -m controllers.computer_vision.component_test.perception_preview \
  --device /dev/video0 \
  --model yolo11n.pt \
  --confidence 0.40 \
  --imgsz 640
```

## Concurrency model

`PerceptionWorker` runs inference on a background thread. Camera capture and
preview remain on the caller's thread. Submitting a newer frame replaces any
older pending frame that inference has not started processing, so the detector
prefers fresh road-scene data over building latency in a frame queue.

Bounding boxes are normalized to `[0, 1]`, allowing inference resolution and
preview resolution to differ without coupling the UI to model input geometry.


## orcUi VISION evaluation screen

The integrated orcUi shell exposes an isolated `VISION` navigation
destination for camera/perception evaluation. It intentionally does not feed
HOME, NAVIGATION, VEHICLE, or other screens while the feature is being
developed.

Start orcUi normally:

```bash
python -m apps.orcUi
```

Select `VISION` from the side navigation. Entering the screen sends a semantic
activation request to `VisionController`. The controller opens the configured camera,
starts YOLO inference when available, and publishes immutable `VisionUiState` snapshots with
RGB image data and normalized object overlays. Leaving the screen sends a
deactivation request; the controller invalidates queued callbacks, stops
inference, restores daytime camera defaults, and releases the camera.

The Tk screen depends only on contracts under `ui/vision`. It renders complete
state snapshots and emits explicit target-state requests for camera mode and AI
enablement. Camera, V4L2, OpenCV, YOLO, ByteTrack, worker, and lifecycle
ownership remain outside the widget. State uses seconds, hertz, normalized
luminance, and normalized image coordinates; the frontend owns display labels
and conversions such as seconds to milliseconds.

The screen provides three processing profiles:

- `AUTO`: select low-light enhancement when mean scene luminance is low.
- `DAY`: show and analyze the unmodified camera frame.
- `LOW LIGHT`: apply CLAHE to the LAB lightness channel before preview and
  inference.

The VISION screen now combines software and hardware profiles. DAY restores the
camera's conservative auto-exposure profile. LOW LIGHT keeps the camera in its
supported auto-exposure mode, applies modest gain/gamma/backlight adjustment,
and then applies CLAHE. The validated camera advertises absolute exposure but
reports that control inactive and rejects writes while streaming, so ORC does
not force it. AUTO uses scene luminance with hysteresis: it enters low-light
below a mean luma of 65 and returns to day above 85, avoiding rapid mode
flapping near the threshold.

The VISION status panel reports the measured scene luminance and the active
hardware profile so profile transitions can be evaluated directly on the VM
before road testing.


## Persistent object tracking

VISION passes YOLO detections through an `ObjectTrackerIf` abstraction backed
initially by ByteTrack. Detection remains independent of tracking: YOLO reports
frame-local observations while the tracker assigns persistent identities over
time.

The VISION overlay renders tracked objects as `LABEL #ID confidence age`, and
the status panel reports active track count and oldest-track age. YOLO uses a
lower candidate threshold in VISION so ByteTrack can use weaker detections to
maintain an existing identity through brief confidence drops.

Tracking state is owned by the perception worker and reset whenever VISION is
started, so IDs are session-local rather than permanent object identities.
Session generations prevent a frame or inference completion queued by a hidden
or closed session from updating the current screen.

Supervision 0.28 deprecated its bundled `ByteTrack` class in favor of
`ByteTrackTracker` from the separate `trackers` distribution. ORC narrowly
suppresses that specific warning while retaining the current tested adapter.
Moving to the replacement requires an explicit dependency and adapter migration
before Supervision 0.31 removes the bundled class.

## Structured logging

`vision.session`, `vision.perception`, `vision.model`, `vision.tracker` and
`vision.camera` describe session/model/tracker loading, capture, profile changes,
cleanup, inference/tracking failures and recovery. Session operation IDs propagate
through the capture and perception threads and queued UI delivery. Normal frame
activity and replaced/discarded frames are DEBUG; lifecycle/profile changes and
recovery are INFO; new failure signatures are WARNING.

A failed inference/tracking frame clears the previous result and leaves the worker
available for the next frame. Stopped generations cannot publish late results.
Restart is rejected while a previous worker/session is still stopping; shutdown
timeouts are recorded, and cleanup attempts each resource even if another fails.
No image bytes, detections, labels, boxes, track identities, model/device paths or
exception messages are added to these records. See the
[device validation guide](../../common/logging/DEVICE_VALIDATION.md).
