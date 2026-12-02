# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Behavior tests for contract-bound vision lifecycle ownership."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Never

import numpy as np

from controllers.computer_vision.camera_frame_processor import (
    CameraFrameProcessor,
    CameraMode,
)
from controllers.computer_vision.object_detector_if import Detection, DetectionFrame
from controllers.computer_vision.object_tracker_if import ObjectTrack, TrackFrame
from controllers.computer_vision.perception_worker import PerceptionWorker
from controllers.computer_vision.vision_controller import VisionController
from hardware_io.camera.camera_controls_if import CameraControlsIf, CameraProfile
from hardware_io.camera.camera_if import CameraFrame, CameraIf
from ui.vision.vision_request_handler_if import VisionRequestHandlerIf
from ui.vision.vision_ui_if import VisionUiIf
from ui.vision.vision_ui_state import VisionCameraMode, VisionLifecycle, VisionUiState


class _Dispatcher:
    def __init__(self) -> None:
        self.callbacks: list[Callable[[], None]] = []

    def dispatch_ui(self, callback: Callable[[], None]) -> None:
        self.callbacks.append(callback)

    def schedule_ui_callback(self, delay_ms: int, callback: Callable[[], None]) -> Never:
        raise AssertionError("Worker deliveries must not call frontend timers")

    def cancel_ui_callback(self, callback_id: object) -> Never:
        raise AssertionError("Worker deliveries must not cancel frontend timers")

    def run_all(self) -> None:
        while self.callbacks:
            self.callbacks.pop(0)()


class _Ui(VisionUiIf):
    def __init__(self) -> None:
        self.handler: VisionRequestHandlerIf | None = None
        self.states: list[VisionUiState] = []

    def set_vision_request_handler(self, handler: VisionRequestHandlerIf | None) -> None:
        self.handler = handler

    def set_vision_state(self, state: VisionUiState) -> None:
        self.states.append(state)


class _Controls(CameraControlsIf):
    def __init__(self) -> None:
        self._current_profile: CameraProfile | None = None
        self.applied: list[CameraProfile] = []
        self.invalidations = 0
        self.restores = 0

    @property
    def current_profile(self) -> CameraProfile | None:
        return self._current_profile

    def apply(self, profile: CameraProfile) -> None:
        self._current_profile = CameraProfile(profile)
        self.applied.append(self._current_profile)

    def invalidate(self) -> None:
        self._current_profile = None
        self.invalidations += 1

    def restore_day_defaults(self) -> None:
        self.restores += 1
        self.apply(CameraProfile.DAY)


class _Camera(CameraIf):
    def __init__(
        self, frame: CameraFrame | None = None, *, open_error: Exception | None = None
    ) -> None:
        self._is_open = False
        self.frame = frame
        self.open_error = open_error
        self.open_attempted = threading.Event()
        self.opened = threading.Event()
        self.read_once = threading.Event()
        self.closed = threading.Event()

    @property
    def is_open(self) -> bool:
        return self._is_open

    def open(self) -> None:
        self.open_attempted.set()
        if self.open_error is not None:
            raise self.open_error
        self._is_open = True
        self.opened.set()

    def read(self) -> CameraFrame:
        if self.frame is not None and not self.read_once.is_set():
            self.read_once.set()
            return self.frame
        self.closed.wait(2.0)
        if not self.is_open:
            raise RuntimeError("camera closed")
        raise RuntimeError("timed out")

    def close(self) -> None:
        self._is_open = False
        self.closed.set()


class _Worker(PerceptionWorker):
    def __init__(self) -> None:
        self._processed = 0
        self._latest: DetectionFrame | None = None
        self._latest_tracks: TrackFrame | None = None
        self.starts = 0
        self.stops = 0

    @property
    def processed_frames(self) -> int:
        return self._processed

    @property
    def latest_result(self) -> DetectionFrame | None:
        return self._latest

    @property
    def latest_tracks(self) -> TrackFrame | None:
        return self._latest_tracks

    def start(self) -> None:
        self.starts += 1

    def submit(self, frame: CameraFrame) -> None:
        self._processed += 1
        self._latest = DetectionFrame(
            frame.timestamp_s,
            frame.sequence,
            12.0,
            (Detection("car", 0.8, 0.1, 0.2, 0.3, 0.4),),
        )
        self._latest_tracks = TrackFrame(
            frame.timestamp_s,
            frame.sequence,
            (ObjectTrack(7, "car", 0.8, 0.1, 0.2, 0.3, 0.4, 1.5),),
        )

    def stop(self) -> None:
        self.stops += 1


def _controller(
    camera: _Camera,
    worker: _Worker | None = None,
    *,
    prepare_model: Callable[[], object] | None = None,
) -> tuple[VisionController, _Dispatcher, _Ui, _Controls]:
    dispatcher, ui, controls = _Dispatcher(), _Ui(), _Controls()
    controller = VisionController(
        dispatcher,
        ui,
        camera,
        controls,
        CameraFrameProcessor(CameraMode.DAY),
        worker or _Worker(),
        source_label="test-camera",
        prepare_model=prepare_model,
    )
    return controller, dispatcher, ui, controls


def _wait(event: threading.Event) -> None:
    assert event.wait(1.0)


def test_camera_only_mode_delivers_frames_and_rejects_ai_enable_without_a_worker() -> None:
    camera = _Camera(CameraFrame(np.zeros((1, 2, 3), dtype=np.uint8), 4.0, 9))
    dispatcher, ui, controls = _Dispatcher(), _Ui(), _Controls()
    controller = VisionController(
        dispatcher,
        ui,
        camera,
        controls,
        CameraFrameProcessor(CameraMode.DAY),
        None,
        source_label="Android Bridge camera",
        ai_unavailable_reason="Tracking unavailable",
    )
    controller.request_ai_enabled(True)
    controller.request_activate()
    _wait(camera.read_once)
    time.sleep(0.01)
    dispatcher.run_all()
    state = ui.states[-1]
    assert state.lifecycle is VisionLifecycle.RUNNING and state.image is not None
    assert not state.ai_available and not state.ai_enabled and not state.objects
    assert state.ai_unavailable_reason == "Tracking unavailable"
    assert state.source_label == "Android Bridge camera"
    controller.request_deactivate()
    dispatcher.run_all()
    assert ui.states[-1].lifecycle is VisionLifecycle.INACTIVE
    assert not camera.is_open


def test_failed_model_preparation_falls_back_to_live_video() -> None:
    camera = _Camera(CameraFrame(np.zeros((1, 2, 3), dtype=np.uint8), 4.0, 9))
    worker = _Worker()

    def unavailable() -> None:
        raise RuntimeError("Model dependencies missing")

    controller, dispatcher, ui, _ = _controller(camera, worker, prepare_model=unavailable)
    controller.request_activate()
    _wait(camera.read_once)
    time.sleep(0.01)
    dispatcher.run_all()
    state = ui.states[-1]
    assert state.image is not None and state.lifecycle is VisionLifecycle.RUNNING
    assert not state.ai_available and not state.ai_enabled
    assert state.ai_unavailable_reason == "Model dependencies missing"
    assert worker.starts == 0
    controller.request_deactivate()


def test_model_failure_after_hide_cannot_enable_camera_or_publish_a_fallback() -> None:
    loading, release = threading.Event(), threading.Event()

    def unavailable() -> None:
        loading.set()
        release.wait(2)
        raise RuntimeError("Late model failure")

    camera = _Camera()
    controller, dispatcher, ui, _ = _controller(camera, prepare_model=unavailable)
    controller.request_activate()
    _wait(loading)
    deactivating = threading.Thread(target=controller.request_deactivate)
    deactivating.start()
    # Wait until hide invalidates this session before allowing model loading
    # to finish. Cleanup cannot close the camera while loading is blocked.
    deadline = time.monotonic() + 1.0
    try:
        while True:
            with controller._lock:
                if not controller._active:
                    break
            assert time.monotonic() < deadline, "deactivation did not start"
            time.sleep(0.001)
    finally:
        release.set()
    deactivating.join(3)
    assert not deactivating.is_alive()
    _wait(camera.closed)
    dispatcher.run_all()
    assert not camera.open_attempted.is_set()
    assert ui.states[-1].lifecycle is VisionLifecycle.INACTIVE


def test_hide_invalidates_queued_active_state_and_releases_camera() -> None:
    """Deliver only inactive state when hide overtakes queued startup state."""
    frame = CameraFrame(np.zeros((1, 1, 3), dtype=np.uint8), 0.0, 0)

    class StreamingCamera(_Camera):
        def read(self) -> CameraFrame:
            self.read_once.set()
            self.closed.wait(0.01)
            return frame

    camera = StreamingCamera()
    controller, dispatcher, ui, controls = _controller(camera)
    controller.request_activate()
    try:
        # A read starts only after the capture thread has queued RUNNING.
        _wait(camera.read_once)
    finally:
        controller.request_deactivate()
    dispatcher.run_all()

    assert ui.states[-1].lifecycle is VisionLifecycle.INACTIVE
    assert all(state.lifecycle is not VisionLifecycle.RUNNING for state in ui.states[1:])
    assert not camera.is_open
    assert controls.restores >= 1


def test_hide_during_lazy_model_load_discards_completion_before_camera_open() -> None:
    """Do not open hardware when a lazy model finishes after the screen hides."""
    loading = threading.Event()
    release = threading.Event()

    def prepare_model() -> None:
        loading.set()
        release.wait(2.0)

    camera = _Camera()
    controller, dispatcher, ui, _controls = _controller(
        camera,
        prepare_model=prepare_model,
    )
    controller.request_activate()
    _wait(loading)

    controller.request_deactivate()
    release.set()
    dispatcher.run_all()

    assert not camera.open_attempted.is_set()
    assert ui.states[-1].lifecycle is VisionLifecycle.INACTIVE


def test_frame_is_published_as_immutable_rgb_state_with_tracks() -> None:
    """Translate backend pixels and tracks into one frontend snapshot."""
    bgr = np.asarray([[[1, 2, 3], [4, 5, 6]]], dtype=np.uint8)
    camera = _Camera(CameraFrame(bgr, 4.0, 9))
    controller, dispatcher, ui, _controls = _controller(camera)
    controller.request_activate()
    _wait(camera.read_once)
    time.sleep(0.01)
    dispatcher.run_all()

    state = ui.states[-1]
    assert state.lifecycle is VisionLifecycle.RUNNING
    assert state.image is not None
    assert state.image.data == bytes((3, 2, 1, 6, 5, 4))
    assert state.objects[0].track_id == 7
    assert state.inference_latency_s == 0.012
    controller.request_deactivate()


def test_worker_delivery_is_queued_and_coalesces_until_ui_drains() -> None:
    controller, dispatcher, ui, _controls = _controller(_Camera())
    first = controller._state(VisionLifecycle.STARTING)
    latest = controller._state(VisionLifecycle.RUNNING)
    initial_count = len(ui.states)

    def publish() -> None:
        controller._publish(0, first)
        controller._publish(0, latest)

    thread = threading.Thread(target=publish)
    thread.start()
    thread.join(timeout=1)
    assert not thread.is_alive()
    assert len(ui.states) == initial_count
    assert len(dispatcher.callbacks) == 1
    dispatcher.run_all()
    assert ui.states[initial_count:] == [latest]
    controller.close()


def test_target_state_requests_are_idempotent_and_do_not_touch_inactive_hardware() -> None:
    """Retain requested values without operating a closed camera device."""
    controller, dispatcher, ui, controls = _controller(_Camera())
    controller.request_camera_mode(VisionCameraMode.LOW_LIGHT)
    controller.request_camera_mode(VisionCameraMode.LOW_LIGHT)
    controller.request_ai_enabled(False)
    controller.request_ai_enabled(False)
    dispatcher.run_all()

    assert controls.applied == []
    assert ui.states[-1].requested_mode is VisionCameraMode.LOW_LIGHT
    assert not ui.states[-1].ai_enabled


def test_startup_failure_is_presented_without_leaking_resources() -> None:
    """Publish an error state and stop runtime resources after open failure."""
    camera = _Camera(open_error=RuntimeError("not present"))
    worker = _Worker()
    controller, dispatcher, ui, _controls = _controller(camera, worker)
    controller.request_activate()
    _wait(camera.open_attempted)
    time.sleep(0.01)
    dispatcher.run_all()

    assert ui.states[-1].lifecycle is VisionLifecycle.ERROR
    assert "not present" in ui.states[-1].status_message
    assert worker.stops == 1


def test_close_disconnects_requests_and_rejects_later_activation() -> None:
    """Permanently detach the UI and ignore activation after composition closes."""
    camera = _Camera()
    controller, dispatcher, ui, _controls = _controller(camera)
    controller.close()
    controller.request_activate()
    dispatcher.run_all()

    assert ui.handler is None
    assert not camera.opened.is_set()


def test_camera_close_runs_on_capture_thread_after_read_returns() -> None:
    class Camera(_Camera):
        release_read = threading.Event()
        close_threads: list[str] = []

        def read(self) -> Never:
            self.read_once.set()
            self.release_read.wait(timeout=2)
            raise RuntimeError("read ended")

        def close(self) -> None:
            self.close_threads.append(threading.current_thread().name)
            super().close()

    camera = Camera()
    controller, _dispatcher, _ui, _controls = _controller(camera)
    controller.request_activate()
    try:
        _wait(camera.read_once)
        camera.release_read.set()
    finally:
        controller.close()
    _wait(camera.closed)
    assert camera.close_threads == ["VisionController"]
